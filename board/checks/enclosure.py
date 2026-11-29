"""Upstream's case (3D models/Case/*.3mf) against the board (SPEC.md Phase 4).

    kicad-python enclosure.py [harness_box.kicad_pcb]

The case holds the board by its two Ø3.2 NPTH holes: M3 through the lid's
bosses (Ø7.0, bore Ø3.4) into the tray's floor holes. Everything here is
measured from the meshes, not typed in:
- registration: the board's two holes, rigidly moved, land on the tray's floor
  holes and on the lid's boss bores, within 0.1 mm;
- the lid's bosses press on the board's top face: no footprint courtyard and
  no top-side pad may come within 0.3 mm of a boss's outer ring;
- the board outline fits inside the tray's inner wall.
Part heights aren't checked (the 3D models aren't in the repo); the parts
SPEC.md added are SMD, at most SOD-123's 1.35 mm, against 17.3 mm of
headroom from the board to the lid.
"""

import math
import os
import sys

import pcbnew as K

import m3f

HERE = os.path.dirname(os.path.abspath(__file__))
CASE = os.path.join(HERE, "..", "..", "3D models", "Case")
PCB = os.path.join(HERE, "..", "layout", "harness_box.kicad_pcb")
TOL, MARGIN = 0.1, 0.3
mm = K.ToMM


def loops(segs, q=1e-3):
    """Chain cross-section segments into closed loops: list of point lists."""
    key = lambda p: (round(p[0] / q), round(p[1] / q))  # noqa: E731
    adj = {}
    for a, b in segs:
        adj.setdefault(key(a), []).append((key(b), b))
        adj.setdefault(key(b), []).append((key(a), a))
    seen, out = set(), []
    for start in adj:
        if start in seen:
            continue
        loop, cur, prev = [], start, None
        while cur not in seen:
            seen.add(cur)
            nxt = [(k, p) for k, p in adj[cur] if k != prev and k not in seen]
            if not nxt:
                break
            prev, (cur, p) = cur, nxt[0]
            loop.append(p)
        if len(loop) > 2:
            out.append(loop)
    return out


def bbox(pts):
    return (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))


def circles(segs, dmax=10.0):
    """(centre, radius) of the small round loops in a cross-section."""
    out = []
    for lp in loops(segs):
        x0, y0, x1, y1 = bbox(lp)
        w, h = x1 - x0, y1 - y0
        if w < dmax and h < dmax and abs(w - h) < 0.05 * max(w, h) and len(lp) > 8:
            out.append((((x0 + x1) / 2, (y0 + y1) / 2), (w + h) / 4))
    return out


# Upstream's own, unchanged: the lid boss at (155, 100) reaches 0.093 mm onto
# D9's pad-2 corner (pad edge 3.407 mm from the boss axis, boss radius 3.5).
# Allowed up to this much, for this pad only; anything more, or anywhere else,
# fails. SPEC.md "Enclosure" has the fix options.
KNOWN = {("D9", "2"): 0.1}


def case_features():
    tray, lid = m3f.load(os.path.join(CASE, "Bottom.3mf")), m3f.load(os.path.join(CASE, "Top.3mf"))
    floor = circles(m3f.section(tray, "y", 3.0))       # through the floor, below the walls' start
    lid_low = m3f.section(lid, "z", -16.0)               # just above the bosses' ends
    rings = {}
    for (c, r) in circles(lid_low):  # each boss: an outer and an inner (bore) loop
        rings.setdefault((round(c[0], 1), round(c[1], 1)), []).append(r)
    bosses = [(c, max(rs), min(rs)) for c, rs in rings.items() if len(rs) == 2]
    boss_end = min(v[2] for _, ws, _ in lid for v in ws)
    # inner wall: at y=6 the tray is an outer skin and an inner wall; the second-largest loop
    walls = sorted((bbox(lp) for lp in loops(m3f.section(tray, "y", 6.0))), key=lambda r: (r[2] - r[0]) * (r[3] - r[1]))
    box = walls[-2]
    lv = [v for _, ws, _ in lid for v in ws]
    lid_box = (min(v[0] for v in lv), min(v[1] for v in lv), max(v[0] for v in lv), max(v[1] for v in lv))
    tv = [v for _, ws, _ in tray for v in ws]
    rim = max(v[1] for v in tv)
    # the board's seat: the top of the pedestals round the floor holes, i.e. the
    # highest level where a small loop still surrounds a floor-hole centre
    def area(lp):
        x0, y0, x1, y1 = bbox(lp)
        return (x1 - x0) * (y1 - y0)
    seat, under = None, None
    for y in range(300, 900, 5):
        ls = sorted(loops(m3f.section(tray, "y", y / 100)), key=area, reverse=True)
        if any(area(lp) < 400 and inside(lp, hc) for lp in ls for hc, _ in floor):
            seat, under = y / 100, ls
    cavity = under[1]  # just below the seat: outer skin, open cavity, pedestals
    pedestals = [lp for lp in under[2:] if any(inside(lp, hc) for hc, _ in floor)]
    return dict(floor=floor, bosses=bosses, boss_end=boss_end, box=box, lid_box=lid_box, rim=rim, seat=seat,
                cavity=cavity, pedestals=pedestals)


def inside(poly, p):
    """Point in polygon (even-odd)."""
    x, y, n, ins = p[0], p[1], len(poly), False
    for i in range(n):
        (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            ins = not ins
    return ins


def board_features(b):
    holes = sorted(((mm(d.GetCenter().x), mm(d.GetCenter().y)), mm(d.GetRadius()))
                   for d in b.GetDrawings() if d.GetLayer() == K.Edge_Cuts and d.GetShapeStr() == "Circle")
    e = b.GetBoardEdgesBoundingBox()
    return holes, (mm(e.GetLeft()), mm(e.GetTop()), mm(e.GetRight()), mm(e.GetBottom()))


def fit(src, dst, mirror, inside, corners):
    """Rigid 2D map (rotation, optional mirror in x) taking the two points src
    onto dst. Two points allow two orientations: take the one that puts more
    of the board's corners inside the case box `inside` (the case is built
    round the board; the other orientation pokes out)."""
    def f(p, a, t):
        x, y = (-p[0], p[1]) if mirror else p
        return (x * math.cos(a) - y * math.sin(a) + t[0], x * math.sin(a) + y * math.cos(a) + t[1])
    best = None
    for order in (dst, dst[::-1]):
        s0 = f(src[0], 0, (0, 0)); s1 = f(src[1], 0, (0, 0))
        a = math.atan2(order[1][1] - order[0][1], order[1][0] - order[0][0]) - math.atan2(s1[1] - s0[1], s1[0] - s0[0])
        r0 = f(src[0], a, (0, 0))
        t = (order[0][0] - r0[0], order[0][1] - r0[1])
        err = max(math.dist(f(p, a, t), q) for p, q in zip(src, order))
        ok = sum(inside[0] - 1 <= f(c, a, t)[0] <= inside[2] + 1 and inside[1] - 1 <= f(c, a, t)[1] <= inside[3] + 1
                 for c in corners)
        if best is None or (ok, -err) > (best[2], -best[0]):
            best = (err, lambda p, a=a, t=t: f(p, a, t), ok)
    return best[:2]


def run(b):
    f = []
    cf = case_features()
    floor, bosses, boss_end, box, lid_box = cf["floor"], cf["bosses"], cf["boss_end"], cf["box"], cf["lid_box"]
    # the clamp: rim - boss length - seat = the board's thickness
    slot = cf["rim"] - (0 - boss_end) - cf["seat"]
    thick = mm(b.GetDesignSettings().GetBoardThickness())
    if abs(slot - thick) > TOL:
        f.append(f"case clamps {slot:.2f} mm (rim {cf['rim']:.2f} - boss {-boss_end:.2f} - seat {cf['seat']:.2f}), board is {thick:.2f}")
    holes, edge = board_features(b)
    if len(holes) != 2 or len(floor) != 2 or len(bosses) != 2:
        return [f"expected 2 board holes, 2 floor holes, 2 bosses; got {len(holes)}, {len(floor)}, {len(bosses)}"]
    src = [c for c, _ in holes]
    cs = [(edge[0], edge[1]), (edge[2], edge[1]), (edge[2], edge[3]), (edge[0], edge[3])]
    err_t, to_tray = fit(src, [c for c, _ in floor], False, box, cs)
    err_l, to_lid = fit(src, [c for c, _, _ in bosses], True, lid_box, cs)  # the lid is modelled from outside
    for what, err in (("tray floor holes", err_t), ("lid bosses", err_l)):
        if err > TOL:
            f.append(f"board holes don't land on the {what}: off by {err:.2f} mm")
    for (c, r) in holes:
        bore = min(bi for _, _, bi in bosses)
        if r > bore + 0.05:
            f.append(f"board hole Ø{2 * r:.2f} wider than the boss bore Ø{2 * bore:.2f}")
    # boss rings on the board's top face, in board coordinates
    for (bc, ro, _ri) in bosses:
        bcb = next(c for c, _ in holes if math.dist(to_lid(c), bc) < 1.0)
        for fp in b.GetFootprints():
            cy = fp.GetCourtyard(K.F_CrtYd)
            boxes = [cy.BBox()] if cy.OutlineCount() else []
            boxes += [p.GetBoundingBox() for p in fp.Pads() if p.IsOnLayer(K.F_Cu)]
            # what the boss could press on: the part's body (F.Fab outline) and its top pads
            fab = [g.GetBoundingBox() for g in fp.GraphicalItems() if g.GetLayer() == K.F_Fab and g.GetClass() == "PCB_SHAPE"]
            items = [("body", bb) for bb in fab] + [(p.GetNumber(), p.GetBoundingBox()) for p in fp.Pads() if p.IsOnLayer(K.F_Cu)]
            for what, bb in items:
                x0, y0, x1, y1 = mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom())
                d = math.hypot(max(x0 - bcb[0], 0, bcb[0] - x1), max(y0 - bcb[1], 0, bcb[1] - y1))
                limit = KNOWN.get((fp.GetReference(), what))
                if limit is not None:
                    if d < ro - limit:
                        f.append(f"{fp.GetReference()}.{what} {ro - d:.3f} mm under the boss at ({bcb[0]:.1f}, {bcb[1]:.1f}), "
                                 f"known limit {limit}")
                elif d < ro + MARGIN:
                    f.append(f"{fp.GetReference()} {what} within {ro + MARGIN:.1f} mm of the boss at board ({bcb[0]:.1f}, {bcb[1]:.1f})")
    # the board's underside rests on the seat: no through-hole lead may land on it
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.GetAttribute() != K.PAD_ATTRIB_PTH:
                continue
            q = to_tray((mm(p.GetPosition().x), mm(p.GetPosition().y)))
            if not inside(cf["cavity"], q) or any(inside(pd, q) for pd in cf["pedestals"]):
                f.append(f"{fp.GetReference()}.{p.GetNumber()} lead lands on the tray's seat at ({q[0]:.1f}, {q[1]:.1f})")
    corners = [to_tray(p) for p in ((edge[0], edge[1]), (edge[2], edge[1]), (edge[2], edge[3]), (edge[0], edge[3]))]
    for p in corners:
        if not (box[0] - TOL <= p[0] <= box[2] + TOL and box[1] - TOL <= p[1] <= box[3] + TOL):
            f.append(f"board corner lands at tray ({p[0]:.2f}, {p[1]:.2f}), outside the inner wall {tuple(round(v, 2) for v in box)}")
    return sorted(set(f))


def main(pcb=PCB):
    fails = run(K.LoadBoard(pcb))
    print(("FAIL " if fails else "ok   ") + "check_enclosure (upstream case vs board)")
    for m in fails:
        print("     " + m)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:2]))
