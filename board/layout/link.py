"""A small deterministic router for the connections freerouting won't make.

Each LINK goes from an SMD pad to its net's copper over In2, which is nearly
empty (a GND pour that refills round anything):
1. a short F.Cu stub from the pad to a via;
2. an A* path on In2, on a 0.2 mm grid, to the nearest same-net copper that
   is present on In2 (a through-hole pad or a via).

Every piece keeps CLEAR from other nets on its layer: tracks, vias, pads and
holes. GND copper is ignored on In1/In2, where the plane and pour refill
round it. Vias go through all four layers, so a via spot is checked on each.
"""

import fnmatch
import heapq
import json
import math
import os

import pcbnew as K

import placement as P

CLEAR, W_STUB, W_IN2, VIA_D, VIA_DRILL = 0.25, 0.3, 0.3, 0.6, 0.3
GRID = 0.2
COPPER = (K.F_Cu, K.In1_Cu, K.In2_Cu, K.B_Cu)
u = K.ToMM


def _classes():
    """(pattern, clearance mm) from the project's netclass patterns, and the default."""
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "harness_box.kicad_pro")) as fh:
        ns = json.load(fh)["net_settings"]
    cl = {c["name"]: c["clearance"] for c in ns["classes"]}
    return [(p["pattern"], cl[p["netclass"]]) for p in ns.get("netclass_patterns") or []], cl["Default"]


PATTERNS, DEFAULT = _classes()


def clearance(b, a, c):
    """DRC's clearance between nets a and c: the larger of their netclasses' (mm)."""
    def one(n):
        return next((v for pat, v in PATTERNS if n and fnmatch.fnmatchcase(n, pat)), DEFAULT)
    return max(CLEAR, one(a), one(c)) + 0.01


def obstacles(b, net, lay):
    """Other nets' copper on `lay`: segments (a, e, half-width, clearance) and
    boxes (x0, y0, x1, y1, clearance)."""
    segs, rects = [], []
    for t in b.GetTracks():
        if t.GetNetname() == net:
            continue
        if lay in (K.In1_Cu, K.In2_Cu) and t.GetNetname() == "GND" and t.GetClass() != "PCB_VIA":
            continue
        c = clearance(b, net, t.GetNetname())
        if t.GetClass() == "PCB_VIA":
            q = (u(t.GetPosition().x), u(t.GetPosition().y))
            # its F.Cu pad: on an inner layer KiCad drops an unconnected via pad, but the
            # hole is still there (hole clearance), so keep the full size everywhere
            segs.append((q, q, u(t.GetWidth(K.F_Cu)) / 2, c))
        elif t.GetLayer() == lay:
            segs.append(((u(t.GetStart().x), u(t.GetStart().y)), (u(t.GetEnd().x), u(t.GetEnd().y)), u(t.GetWidth()) / 2, c))
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.GetNetname() == net and p.GetNetname():
                continue
            hole = p.GetAttribute() == K.PAD_ATTRIB_NPTH or p.HasHole()
            if not (p.IsOnLayer(lay) or hole):
                continue
            if lay in (K.In1_Cu, K.In2_Cu) and p.GetNetname() == "GND" and not hole:
                continue
            bb = p.GetBoundingBox()
            rects.append((u(bb.GetLeft()), u(bb.GetTop()), u(bb.GetRight()), u(bb.GetBottom()), clearance(b, net, p.GetNetname())))
    for d in b.GetDrawings():
        if d.GetLayer() == K.Edge_Cuts and d.GetShapeStr() == "Circle":
            c, r = d.GetCenter(), u(d.GetRadius())
            rects.append((u(c.x) - r, u(c.y) - r, u(c.x) + r, u(c.y) + r, CLEAR + 0.01))
    return segs, rects


def seg_seg(a, e, s0, s1):
    if P.crosses(a, e, s0, s1):
        return 0.0
    return min(P.seg_dist(*a, *s0, *s1), P.seg_dist(*e, *s0, *s1), P.seg_dist(*s0, *a, *e), P.seg_dist(*s1, *a, *e))


def clear(obs, a, e, half):
    """Does the segment a-e of half-width `half` keep DRC clearance from obs?"""
    segs, rects = obs
    lo = (min(a[0], e[0]) - half - 2.5, min(a[1], e[1]) - half - 2.5)
    hi = (max(a[0], e[0]) + half + 2.5, max(a[1], e[1]) + half + 2.5)
    for s0, s1, h, c in segs:
        if max(s0[0], s1[0]) < lo[0] or min(s0[0], s1[0]) > hi[0] or max(s0[1], s1[1]) < lo[1] or min(s0[1], s1[1]) > hi[1]:
            continue  # quick reject: far from this segment
        if seg_seg(a, e, s0, s1) < c + half + h:
            return False
    for x0, y0, x1, y1, c in rects:
        if x1 < lo[0] or x0 > hi[0] or y1 < lo[1] or y0 > hi[1]:
            continue
        g = c + half
        if P.rect_seg_dist((x0 - g, y0 - g, x1 + g, y1 + g), a, e) == 0.0:
            return False
    return True


def targets(b, net, lay=K.In2_Cu):
    """Same-net points present on In2: through-hole pads and vias."""
    out = [(u(t.GetPosition().x), u(t.GetPosition().y)) for t in b.GetTracks()
           if t.GetClass() == "PCB_VIA" and t.GetNetname() == net]
    out += [(u(p.GetPosition().x), u(p.GetPosition().y)) for f in b.GetFootprints() for p in f.Pads()
            if p.GetNetname() == net and p.IsOnLayer(lay) and p.GetAttribute() == K.PAD_ATTRIB_PTH]
    return out


def astar(obs, start, goals, box, half):
    """Grid A* on one layer from start to the nearest goal point."""
    def cell(p):
        return (round((p[0] - box[0]) / GRID), round((p[1] - box[1]) / GRID))

    def pt(c):
        return (box[0] + c[0] * GRID, box[1] + c[1] * GRID)
    gc = {cell(g): g for g in goals}
    s = cell(start)
    h = lambda c: min(math.dist(pt(c), g) for g in goals)  # noqa: E731
    openq, came, cost, ok = [(h(s), s)], {s: None}, {s: 0.0}, {}

    def free(c):
        if c not in ok:
            p = pt(c)
            ok[c] = box[0] <= p[0] <= box[2] and box[1] <= p[1] <= box[3] and clear(obs, p, p, half)
        return ok[c]
    steps = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]
    n = 0
    while openq and n < 200000:  # bounded by expansions, not wall-clock (leaf-gw's lesson)
        n += 1
        _, c = heapq.heappop(openq)
        near_goal = [g for gcell, g in gc.items() if math.dist(pt(c), g) < 1.0]
        if near_goal and clear(obs, pt(c), near_goal[0], half):
            path, k = [near_goal[0]], c
            while k is not None:
                path.append(pt(k))
                k = came[k]
            return path[::-1]
        for dx, dy in steps:
            nb = (c[0] + dx, c[1] + dy)
            if not free(nb) or not clear(obs, pt(c), pt(nb), half):
                continue
            nc = cost[c] + math.hypot(dx, dy) * GRID + (0.05 if (dx and dy) else 0)
            if nc < cost.get(nb, 1e9):
                cost[nb], came[nb] = nc, c
                heapq.heappush(openq, (nc + h(nb), nb))
    return None


def simplify(path):
    out = [path[0]]
    for i in range(1, len(path) - 1):
        a, b, c = out[-1], path[i], path[i + 1]
        if abs((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])) > 1e-9:
            out.append(b)
    out.append(path[-1])
    return out


def add_track(b, net, lay, a, e, w):
    t = K.PCB_TRACK(b)
    t.SetStart(K.VECTOR2I(K.FromMM(a[0]), K.FromMM(a[1])))
    t.SetEnd(K.VECTOR2I(K.FromMM(e[0]), K.FromMM(e[1])))
    t.SetWidth(K.FromMM(w))
    t.SetLayer(lay)
    t.SetNet(b.FindNet(net))
    b.Add(t)


def link(b, ref, num):
    """Route pad ref.num to its net over In2. Returns a description, or raises."""
    pad = next(p for f in b.GetFootprints() if f.GetReference() == ref for p in f.Pads() if p.GetNumber() == num)
    net = pad.GetNetname()
    c = (u(pad.GetPosition().x), u(pad.GetPosition().y))
    obs = {lay: obstacles(b, net, lay) for lay in COPPER}
    goals = [g for g in targets(b, net) if math.dist(g, c) > 0.01]
    e = b.GetBoardEdgesBoundingBox()
    box = (u(e.GetLeft()) + 1, u(e.GetTop()) + 1, u(e.GetRight()) - 1, u(e.GetBottom()) - 1)
    # via spots nearest the pad: clear on every layer, stub clear on F.Cu
    spots = sorted(((i * GRID) ** 2 + (j * GRID) ** 2, (c[0] + i * GRID, c[1] + j * GRID))
                   for i in range(-15, 16) for j in range(-15, 16))
    for _d, v in spots:
        if pad.HitTest(K.VECTOR2I(K.FromMM(v[0]), K.FromMM(v[1])), K.FromMM(VIA_D / 2 + 0.2)):
            continue  # no via in (or against) the pad
        if not all(clear(obs[lay], v, v, VIA_D / 2) for lay in COPPER):
            continue
        if not clear(obs[K.F_Cu], c, v, W_STUB / 2):
            continue
        path = astar(obs[K.In2_Cu], v, goals, box, W_IN2 / 2)
        if path is None:
            continue
        path = simplify(path)
        add_track(b, net, K.F_Cu, c, v, W_STUB)
        via = K.PCB_VIA(b)
        via.SetPosition(K.VECTOR2I(K.FromMM(v[0]), K.FromMM(v[1])))
        via.SetWidth(K.FromMM(VIA_D))
        via.SetDrill(K.FromMM(VIA_DRILL))
        via.SetNet(b.FindNet(net))
        b.Add(via)
        for a, e2 in zip(path, path[1:]):
            add_track(b, net, K.In2_Cu, a, e2, W_IN2)
        return f"{ref}.{num} ({net}): via at ({v[0]:.1f}, {v[1]:.1f}), {len(path) - 1} In2 segments to ({path[-1][0]:.1f}, {path[-1][1]:.1f})"
    raise SystemExit(f"link: no route from {ref}.{num} ({net}) over In2")


def tht_link(b, a, z, width):
    """A wide In2 path between two through-hole pads of one net (both present on
    In2), in parallel with whatever copper already joins them. a, z: (ref, pad)."""
    pads = {(f.GetReference(), p.GetNumber()): p for f in b.GetFootprints() for p in f.Pads()}
    pa, pz = pads[a], pads[z]
    net = pa.GetNetname()
    assert net and net == pz.GetNetname(), (a, z)
    obs = obstacles(b, net, K.In2_Cu)
    e = b.GetBoardEdgesBoundingBox()
    box = (u(e.GetLeft()) + 1, u(e.GetTop()) + 1, u(e.GetRight()) - 1, u(e.GetBottom()) - 1)
    s = (u(pa.GetPosition().x), u(pa.GetPosition().y))
    g = (u(pz.GetPosition().x), u(pz.GetPosition().y))
    path = astar(obs, s, [g], box, width / 2)
    if path is None:
        raise SystemExit(f"link: no {width} mm In2 path {a} -> {z} ({net})")
    path = simplify(path)
    for p, q in zip(path, path[1:]):
        add_track(b, net, K.In2_Cu, p, q, width)
    return f"{a[0]}.{a[1]} -> {z[0]}.{z[1]} ({net}): {len(path) - 1} In2 segments at {width} mm"
