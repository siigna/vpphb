"""Build the harness box board from upstream's layout and the generated netlist.

    kicad-python build.py [OUTDIR]

Stages:
1. renet (renet.py): upstream copper onto the generated netlist.
2. Swap J1-J4 to the edge-trimmed library.
3. Place SPEC.md's new parts (placement.py).
4. Fixed routes (routes.py).
5. freerouting for the rest, with existing copper protected.
6. Zones, GND return vias and stitching.
7. Silk cleanup.

The result is saved to OUTDIR (default: this directory) as
harness_box.kicad_pcb with its .kicad_pro and fp-lib-table, but only when DRC
is fully clean.
"""

import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

from collections import Counter

import pcbnew as K

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "checks"))
from netlist import Netlist  # noqa: E402

import placement  # noqa: E402
import link  # noqa: E402
import renet  # noqa: E402
import routes  # noqa: E402
from fplib import PCB_FILES, load_footprint  # noqa: E402

UPSTREAM = os.path.join(PCB_FILES, "Passthrough_HarnessBox_Final.kicad_pcb")
NET = os.path.join(HERE, "..", "out", "harness_box.net")
VIA = (0.6, 0.3)  # upstream's via (diameter, drill), mm


def mm(v):
    return K.FromMM(v)


def swap_footprints(b, nl):
    """Board footprints whose netlist footprint names another library (J1-J4:
    harness_box, edge silk trimmed) are replaced by that library's copy, in
    place: same position, rotation, pad nets and field placement."""
    for old in list(b.GetFootprints()):
        ref = old.GetReference()
        want = nl.comps.get(ref, {}).get("footprint", "")
        if not want or old.GetFPID().GetUniStringLibId() == want:
            continue
        nick, name = want.split(":", 1)
        new = load_footprint(nick, name)
        b.Add(new)
        new.SetPosition(old.GetPosition())
        new.SetOrientation(old.GetOrientation())
        new.SetReference(ref)
        new.SetValue(old.GetValue())
        for nf, of in ((new.Reference(), old.Reference()), (new.Value(), old.Value())):
            nf.SetPosition(of.GetPosition())
            nf.SetTextAngle(of.GetTextAngle())
            nf.SetLayer(of.GetLayer())
            nf.SetVisible(of.IsVisible())
            nf.SetAttributes(of)
        nets = {p.GetNumber(): p.GetNet() for p in old.Pads()}
        for p in new.Pads():
            if p.GetNumber() in nets:
                p.SetNet(nets[p.GetNumber()])
        b.Delete(old)


def place(b, nl, only=None):
    for ref, (x, y, rot) in placement.PLACED.items():
        if only is not None and ref not in only:
            continue
        lib, name, _c, _n = placement.NEW[ref]
        fp = load_footprint(lib, name)
        fp.SetReference(ref)
        comp = nl.comps[ref]
        fp.SetValue(comp["value"])
        b.Add(fp)
        fp.SetPosition(K.VECTOR2I(mm(x), mm(y)))
        fp.SetOrientationDegrees(rot)
        for p in fp.Pads():
            name = nl.net_of(ref, p.GetNumber())
            p.SetNet(renet.net_item(b, name) if name else b.FindNet(""))


def dsn_prepare(txt):
    """Protect existing wires; take GND out (the pours and placed vias carry it);
    new VIN copper at 0.6 mm (the Power class's 2 mm can't reach an 0603 pad)."""
    txt = txt.replace("(type route)", "(type protect)")
    txt = re.sub(r"\n\s*\(plane GND \(polygon[^)]*\)\)", "", txt)
    txt = re.sub(r"\n\s*\(net GND\n\s*\(pins[^)]*\)\n\s*\)", "", txt)
    txt = re.sub(r"(\(class \S+[^(]*?) GND\b", r"\1", txt)
    txt = re.sub(r"\(wire \(path [^)]*\)\(net GND\)\(type protect\)\)", lambda m: m.group(0).replace("(net GND)", ""), txt)
    txt = re.sub(r"(\(class Power[^)]*\(circuit\s*\(use_via [^)]*\)\s*\)\s*\(rule\s*\(width )2000", r"\g<1>600", txt)
    # ... and the Power class's 2.0/1.0 mm via fits nowhere near the new 0603 parts
    txt = re.sub(r'(\(class Power[^(]*\(circuit\s*\(use_via )"Via\[0-3\]_2000:1000_um"', r'\1"Via[0-3]_600:300_um"', txt)
    # In1 is the GND plane: freerouting routes on "power" layers too, so a
    # board-sized keepout on In1 is what actually keeps it off
    m = re.search(r"\(boundary\s*\(path pcb 0\s+([-\d.\s]+)\)", txt)
    keep = f'\n    (keepout "in1_plane" (polygon In1.Cu 0 {" ".join(m.group(1).split())}))'
    end = txt.index(")", m.end()) + 1  # the boundary's own closing paren
    return txt[:end] + keep + txt[end:]


def snapshot(b, net):
    """Geometry of a net's tracks and vias (SES import replaces all routing)."""
    out = []
    for t in b.GetTracks():
        if t.GetNetname() != net:
            continue
        if t.GetClass() == "PCB_VIA":
            p = t.GetPosition()  # copy the numbers: the import deletes the objects these point into
            out.append(("via", (p.x, p.y), t.GetWidth(K.F_Cu), t.GetDrill()))
        else:
            s, e = t.GetStart(), t.GetEnd()
            out.append(("track", (s.x, s.y), (e.x, e.y), t.GetWidth(), t.GetLayer()))
    return out


def restore(b, net, items):
    n = b.FindNet(net)
    for it in items:
        if it[0] == "via":
            v = K.PCB_VIA(b)
            v.SetPosition(K.VECTOR2I(*it[1]))
            v.SetWidth(it[2])
            v.SetDrill(it[3])
            v.SetNet(n)
            b.Add(v)
        else:
            t = K.PCB_TRACK(b)
            t.SetStart(K.VECTOR2I(*it[1]))
            t.SetEnd(K.VECTOR2I(*it[2]))
            t.SetWidth(it[3])
            t.SetLayer(it[4])
            t.SetNet(n)
            b.Add(t)


def autoroute(b, work, passes=40):
    """DSN -> freerouting -> SES. Upstream's (and every existing) wire is
    protected, so freerouting only adds copper for what is still open.
    freerouting isn't deterministic: validity is what must reproduce."""
    dsn, ses = os.path.join(work, "board.dsn"), os.path.join(work, "board.ses")
    if not K.ExportSpecctraDSN(b, dsn):
        raise SystemExit("DSN export failed")
    with open(dsn) as fh:
        txt = dsn_prepare(fh.read())
    with open(dsn, "w") as fh:
        fh.write(txt)
    cmd = ["freerouting", "-de", dsn, "-do", ses, "-mp", str(passes), "-mt", "1", "--gui.enabled=false"]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=900)  # wall-time cap only; passes bound the search
    with open(os.path.join(work, "freerouting.log"), "w") as fh:
        fh.write(r.stdout + r.stderr)
    if r.returncode != 0 or not os.path.exists(ses):
        raise SystemExit(f"freerouting failed, see {work}/freerouting.log")
    gnd = snapshot(b, "GND")
    if not K.ImportSpecctraSES(b, ses):
        raise SystemExit("SES import failed")
    restore(b, "GND", gnd)
    # the import re-creates every via and takes its drill from the netclass
    # (upstream's Power class: a 1.0 mm drill), so VIN vias came back 0.6 / 1.0
    for v in b.GetTracks():
        if v.GetClass() == "PCB_VIA" and (v.GetDrill() != mm(VIA[1]) or v.GetWidth(K.F_Cu) != mm(VIA[0])):
            v.SetWidth(mm(VIA[0]))
            v.SetDrill(mm(VIA[1]))


def lay_routes(b):
    for net, layer, w, pts in routes.ROUTES:
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            t = K.PCB_TRACK(b)
            t.SetStart(K.VECTOR2I(mm(x0), mm(y0)))
            t.SetEnd(K.VECTOR2I(mm(x1), mm(y1)))
            t.SetWidth(mm(w))
            t.SetLayer(b.GetLayerID(layer))
            t.SetNet(b.FindNet(net))
            b.Add(t)
    for net, (x, y) in routes.VIAS:
        v = K.PCB_VIA(b)
        v.SetPosition(K.VECTOR2I(mm(x), mm(y)))
        v.SetWidth(mm(VIA[0]))
        v.SetDrill(mm(VIA[1]))
        v.SetNet(b.FindNet(net))
        b.Add(v)


GND_LAYERS = (K.F_Cu, K.In1_Cu, K.In2_Cu, K.B_Cu)
# GND pads that get a via of their own: D1's (review blocker 4) and the new
# decoupling / clamp returns (SPEC.md P4-P6)
# (C1's is a fixed route: routes.py). return_vias adds every other SMD GND pad
# of the parts SPEC.md added: a pad walled in by traces otherwise leaves its
# patch of pour isolated (review round 1 parts Q2-Q4, R10, R13)
RETURN_VIAS = [("D1", "3"), ("C2", "2"), ("D6", "2"), ("D7", "2")]


def gnd_zone(b):
    z = [z for z in b.Zones() if z.GetNetname() == "GND"][0]
    ls = z.GetLayerSet()
    ls.AddLayer(K.In2_Cu)  # review blocker 5: B.Cu signals get a reference next door
    z.SetLayerSet(ls)
    z.SetIslandRemovalMode(K.ISLAND_REMOVAL_MODE_ALWAYS)  # no floating GND fragments
    # thermal reliefs on through-hole pads only: four solid planes on a THT pad
    # starve the joint of heat (review round 1); SMD pads stay solid
    z.SetPadConnection(K.ZONE_CONNECTION_THT_THERMAL)
    return z


def fill(b):
    K.ZONE_FILLER(b).Fill(b.Zones())


def in_fill(z, lay, p, r):
    """Is a disc of radius r at p wholly inside z's fill on lay?"""
    fp = z.GetFilledPolysList(lay)
    pts = [p] + [K.VECTOR2I(int(p.x + r * math.cos(a)), int(p.y + r * math.sin(a))) for a in [i * math.pi / 6 for i in range(12)]]
    return any(all(fp.Outline(i).PointInside(q) for q in pts) for i in range(fp.OutlineCount()))


def pad_boxes(b, grow):
    """Every pad's box grown by `grow` (nm): no via in or against a pad."""
    out = []
    for f in b.GetFootprints():
        for p in f.Pads():
            bb = p.GetBoundingBox()
            out.append((bb.GetLeft() - grow, bb.GetTop() - grow, bb.GetRight() + grow, bb.GetBottom() + grow))
    return out


def via_spot(z, centre, radius, step=0.2, link_from=None):
    """via_spot_at with a 0.2 mm via-to-pad margin, else JLC's 0.1 mm minimum mask web."""
    for margin in (0.2, 0.1):
        p = via_spot_at(z, centre, radius, step, link_from, margin)
        if p is not None:
            return p
    return None


def via_spot_at(z, centre, radius, step, link_from, margin):
    """Nearest point to centre (within radius, mm) where a via sits inside GND
    fill on every layer, so it clears every other net by the zone's clearance,
    and off every pad (no via-in-pad: solder wicks down it)."""
    r = mm(VIA[0] / 2 + 0.05)
    pads = pad_boxes(z.GetBoard(), mm(VIA[0] / 2 + margin))  # solder-mask web to the pads
    vias = [t.GetPosition() for t in z.GetBoard().GetTracks() if t.GetClass() == "PCB_VIA"]
    n = int(radius / step)
    cands = sorted(((i * step) ** 2 + (j * step) ** 2, i, j) for i in range(-n, n + 1) for j in range(-n, n + 1))
    for d2, i, j in cands:
        if d2 > radius ** 2:
            break
        p = K.VECTOR2I(centre.x + mm(i * step), centre.y + mm(j * step))
        if any(x0 < p.x < x1 and y0 < p.y < y1 for x0, y0, x1, y1 in pads):
            continue
        if any((v.x - p.x) ** 2 + (v.y - p.y) ** 2 < mm(VIA[0] + 0.3) ** 2 for v in vias):
            continue  # hole to hole: keep apart from every other via
        if all(in_fill(z, lay, p, r) for lay in GND_LAYERS) and (link_from is None or link_ok(z, link_from, p)):
            return p
    return None


LINK_W = 0.4  # mm, return-via link track


CLEAR = 0.25  # mm, return-via link to any other net


def link_ok(z, pad, p):
    """The straight F.Cu link pad -> p keeps CLEAR from every other net's
    F.Cu track, via and pad."""
    b, net, u = z.GetBoard(), pad.GetNetname(), K.ToMM
    a = (u(pad.GetPosition().x), u(pad.GetPosition().y))
    e = (u(p.x), u(p.y))
    for t in b.GetTracks():
        if t.GetNetname() == net:
            continue
        if t.GetClass() == "PCB_VIA":
            q = t.GetPosition()
            if placement.seg_dist(u(q.x), u(q.y), *a, *e) < CLEAR + u(t.GetWidth(K.F_Cu)) / 2 + LINK_W / 2:
                return False
        elif t.GetLayer() == K.F_Cu:
            s0, s1 = (u(t.GetStart().x), u(t.GetStart().y)), (u(t.GetEnd().x), u(t.GetEnd().y))
            d = 0.0 if placement.crosses(a, e, s0, s1) else min(
                placement.seg_dist(*a, *s0, *s1), placement.seg_dist(*e, *s0, *s1),
                placement.seg_dist(*s0, *a, *e), placement.seg_dist(*s1, *a, *e))
            if d < CLEAR + u(t.GetWidth()) / 2 + LINK_W / 2:
                return False
    for f in b.GetFootprints():
        for q in f.Pads():
            if q.GetNetname() == net or not q.IsOnLayer(K.F_Cu):
                continue
            bb = q.GetBoundingBox()
            g = CLEAR + LINK_W / 2
            if placement.rect_seg_dist((u(bb.GetLeft()) - g, u(bb.GetTop()) - g, u(bb.GetRight()) + g, u(bb.GetBottom()) + g), a, e) == 0.0:
                return False
    return True


def add_via(b, net, p):
    v = K.PCB_VIA(b)
    v.SetPosition(p)
    v.SetWidth(mm(VIA[0]))
    v.SetDrill(mm(VIA[1]))
    v.SetNet(b.FindNet(net))
    b.Add(v)
    return v


def return_vias(b, z):
    pads = {(f.GetReference(), p.GetNumber()): p for f in b.GetFootprints() for p in f.Pads()}
    gvias = [t.GetPosition() for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() == "GND"]
    want = list(RETURN_VIAS) + sorted(
        k for k, p in pads.items() if k[0] in placement.PLACED and k[0] != "C1" and p.GetNetname() == "GND"
        and p.GetAttribute() == K.PAD_ATTRIB_SMD and k not in RETURN_VIAS)
    for ref, num in want:
        pad = pads[(ref, num)]
        q = pad.GetPosition()
        if (ref, num) == ("D1", "3") and any((v.x - q.x) ** 2 + (v.y - q.y) ** 2 <= mm(1.6) ** 2 for v in gvias):
            continue  # D1 has upstream's GND via 1.37 mm away (review blocker 4 already met)
        p = via_spot(z, pad.GetPosition(), 3.0, link_from=pad)
        if p is None:
            raise SystemExit(f"no room for a GND via by {ref}.{num}")
        gvias.append(p)
        add_via(b, "GND", p)
        t = K.PCB_TRACK(b)  # short F.Cu link pad -> via
        t.SetStart(pad.GetPosition())
        t.SetEnd(p)
        t.SetWidth(mm(LINK_W))
        t.SetLayer(K.F_Cu)
        t.SetNet(b.FindNet("GND"))
        b.Add(t)
    fill(b)


def gnd_groups(b, z):
    """Filled GND outlines joined through GND vias / THT pads: list of groups,
    biggest first; each group a list of (layer, outline index)."""
    nodes = [(lay, i) for lay in GND_LAYERS for i in range(z.GetFilledPolysList(lay).OutlineCount())]
    links = [t.GetPosition() for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() == "GND"]
    links += [p.GetPosition() for f in b.GetFootprints() for p in f.Pads()
              if p.GetNetname() == "GND" and p.GetAttribute() == K.PAD_ATTRIB_PTH]
    parent = list(range(len(nodes)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for pos in links:
        hit = [k for k, (lay, i) in enumerate(nodes) if z.GetFilledPolysList(lay).Outline(i).PointInside(pos)]
        for k in hit[1:]:
            parent[find(k)] = find(hit[0])
    groups = {}
    for k in range(len(nodes)):
        groups.setdefault(find(k), []).append(nodes[k])
    return sorted(groups.values(), key=len, reverse=True)


STITCH_PITCH, STITCH_MIN_AREA = 5.0, 100.0  # mm, mm2


def stitch_grid(b, z):
    """A GND via about every STITCH_PITCH mm inside each F.Cu pour piece over
    STITCH_MIN_AREA mm2 (review round 2: the big pours hung on one or two
    vias, next to the CAN and FlexRay pass-throughs). Each via goes where
    via_spot finds GND fill on every layer within 1 mm of the grid point."""
    fp = z.GetFilledPolysList(K.F_Cu)
    added = 0
    for i in range(fp.OutlineCount()):
        o = fp.Outline(i)
        if K.ToMM(K.ToMM(abs(o.Area()))) < STITCH_MIN_AREA:
            continue
        bb = o.BBox()
        x = K.ToMM(bb.GetLeft()) + STITCH_PITCH / 2
        while x < K.ToMM(bb.GetRight()):
            y = K.ToMM(bb.GetTop()) + STITCH_PITCH / 2
            while y < K.ToMM(bb.GetBottom()):
                c = K.VECTOR2I(mm(x), mm(y))
                if o.PointInside(c):
                    p = via_spot(z, c, 1.0)
                    if p is not None:
                        add_via(b, "GND", p)
                        added += 1
                y += STITCH_PITCH
            x += STITCH_PITCH
    fill(b)
    return added


def stitch(b, z, rounds=6):
    """Via every GND fragment that the pour reaches only through an SMD pad
    into the rest of the plane."""
    for _ in range(rounds):
        groups = gnd_groups(b, z)
        if len(groups) == 1:
            return 0
        placed = 0
        for g in groups[1:]:
            for lay, i in g:
                bb = z.GetFilledPolysList(lay).Outline(i).BBox()
                p = via_spot(z, bb.Centre(), max(K.ToMM(bb.GetWidth()), K.ToMM(bb.GetHeight())) / 2 + 0.2)
                if p is not None:
                    add_via(b, "GND", p)
                    placed += 1
                    break
        if not placed:
            return len(groups) - 1
        fill(b)
    return len(gnd_groups(b, z)) - 1


COPPER_ERRORS = {"clearance", "shorting_items", "tracks_crossing", "hole_clearance", "track_width",
                 "annular_width", "copper_edge_clearance", "solder_mask_bridge", "track_dangling",
                 "via_dangling", "holes_co_located", "hole_to_hole", "drill_out_of_range", "items_not_allowed"}


def drc(pcb, js):
    """kicad-cli DRC with the project's rules: (violations by type, unconnected count)."""
    subprocess.run(["kicad-cli", "pcb", "drc", "--severity-all", "--format", "json", "-o", js, pcb],
                   capture_output=True, text=True, check=False)
    with open(js) as fh:
        d = json.load(fh)
    return Counter(v["type"] for v in d["violations"]), len(d["unconnected_items"])


def silk_cleanup(b):
    """Reference text that lands on a pad or another part's silk goes to F.Fab
    (JLC assembles from the CPL; refs stay on the fab drawing)."""
    def box(it):
        bb = it.GetBoundingBox()
        return (bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom())

    def hit(a, c):
        return a[0] < c[2] and c[0] < a[2] and a[1] < c[3] and c[1] < a[3]
    fps = list(b.GetFootprints())
    pads = [(f.GetReference(), box(p)) for f in fps for p in f.Pads() if p.IsOnLayer(K.F_Cu)]
    silk = [(f.GetReference(), box(g)) for f in fps for g in f.GraphicalItems() if g.GetLayer() == K.F_SilkS]
    moved = []
    for f in fps:
        ref = f.Reference()
        if ref.GetLayer() != K.F_SilkS or not ref.IsVisible():
            continue
        r = box(ref)
        if f.GetReference() in placement.PLACED or any(hit(r, c) for _o, c in pads) or \
           any(o != f.GetReference() and hit(r, c) for o, c in silk + [(g.GetReference(), box(g.Reference())) for g in fps if g is not f and g.Reference().GetLayer() == K.F_SilkS]):
            ref.SetLayer(K.F_Fab)
            moved.append(f.GetReference())
    return moved


def write_lib_table(out):
    """fp-lib-table for a board in `out`, relative to it (${KIPRJMOD})."""
    rel = os.path.relpath(PCB_FILES, out)
    with open(os.path.join(out, "fp-lib-table"), "w") as f:
        f.write("(fp_lib_table\n\t(version 7)\n")
        for nick in ("My_Components", "Footprints"):
            f.write(f'\t(lib (name "{nick}")(type "KiCad")(uri "${{KIPRJMOD}}/{rel}/{nick}.pretty")(options "")(descr ""))\n')
        own = os.path.relpath(os.path.join(HERE, "..", "footprints", "harness_box.pretty"), out)
        f.write(f'\t(lib (name "harness_box")(type "KiCad")(uri "${{KIPRJMOD}}/{own}")(options "")(descr "J1-J4, edge silk trimmed"))\n')
        for nick in sorted({lib for lib, *_ in placement.NEW.values()} - {"My_Components", "Footprints"}):
            f.write(f'\t(lib (name "{nick}")(type "KiCad")(uri "${{KICAD9_FOOTPRINT_DIR}}/{nick}.pretty")(options "")(descr "KiCad stock"))\n')
        f.write(")\n")


# upstream's board texts: the back-side labels by J3.26/J3.13 named the VCU's
# +30 feed "12v" and its sensor-ground output "GND", inviting exactly the tie
# SPEC.md P2/P3 withdrew (review round 1)
RELABEL = {"12v": "+30", "GND\n": None}  # None: delete (no room for "SGND" between J3's pads)
MIN_SILK = 0.15  # mm, JLC's printable silkscreen line
# upstream's vertical labels run along J3/J4, where the review-round-1 parts now
# sit on the front: they move to the back, mirrored, in the same place
TO_BACK = {"Connect to VCU", "Connect to CAR Harness"}


def board_texts(b):
    for d in list(b.GetDrawings()):
        if d.GetClass() != "PCB_TEXT":
            continue
        if d.GetLayer() == K.B_SilkS and d.GetText() in RELABEL:
            if RELABEL[d.GetText()] is None:
                b.Delete(d)
                continue
            d.SetText(RELABEL[d.GetText()])
        if d.GetLayer() == K.F_SilkS and d.GetText() in TO_BACK:
            d.SetLayer(K.B_SilkS)
            d.SetMirrored(True)
            # mirrored, the text grows the other way: bring it back inside the outline
            e, bb, m = b.GetBoardEdgesBoundingBox(), d.GetBoundingBox(), mm(0.5)
            dx = max(0, e.GetLeft() + m - bb.GetLeft()) - max(0, bb.GetRight() - (e.GetRight() - m))
            dy = max(0, e.GetTop() + m - bb.GetTop()) - max(0, bb.GetBottom() - (e.GetBottom() - m))
            d.Move(K.VECTOR2I(dx, dy))
        if d.GetLayer() in (K.F_SilkS, K.B_SilkS) and d.GetTextThickness() < mm(MIN_SILK):
            d.SetTextThickness(mm(MIN_SILK))


WIDEN = [("VIN", 1.5)]  # (net, target mm): the comma's supply, J2 -> J1 (review round 1)
# clearance to other nets: link.clearance, i.e. the larger netclass clearance (VIN's is 0.3)


def trunk_keys(b):
    """Segments (mm) of the WIDEN nets as upstream routed them, before links and
    freerouting: the J2 -> J1 supply. The new gate links carry microamps."""
    u = K.ToMM
    return [((u(t.GetStart().x), u(t.GetStart().y)), (u(t.GetEnd().x), u(t.GetEnd().y)))
            for t in b.GetTracks() if t.GetClass() == "PCB_TRACK" and t.GetNetname() in dict(WIDEN)]


def on_trunk(t, keys):
    """Both ends on a recorded trunk segment (the SES import splits and reorders them)."""
    u = K.ToMM
    ends = [(u(t.GetStart().x), u(t.GetStart().y)), (u(t.GetEnd().x), u(t.GetEnd().y))]
    return any(all(placement.seg_dist(*p, *a, *e) < 0.01 for p in ends) for a, e in keys)


def widen(b, keys):
    """Each trunk segment of a WIDEN net gets the widest width up to the target
    (in 0.1 mm steps, never narrower than it is) that keeps the netclass
    clearance from other nets' copper on its layer."""
    u = K.ToMM
    out = {}
    for net, target in WIDEN:
        for t in [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK" and t.GetNetname() == net
                  and on_trunk(t, keys)]:
            a = (u(t.GetStart().x), u(t.GetStart().y))
            e = (u(t.GetEnd().x), u(t.GetEnd().y))
            room = 99.0
            for o in b.GetTracks():
                if o.GetNetname() == net:
                    continue
                cl = link.clearance(b, net, o.GetNetname()) + 0.02
                if o.GetClass() == "PCB_VIA":
                    q = o.GetPosition()
                    d = placement.seg_dist(u(q.x), u(q.y), *a, *e) - u(o.GetWidth(t.GetLayer())) / 2 - cl
                elif o.GetLayer() == t.GetLayer():
                    s0, s1 = (u(o.GetStart().x), u(o.GetStart().y)), (u(o.GetEnd().x), u(o.GetEnd().y))
                    d = (0.0 if placement.crosses(a, e, s0, s1) else min(
                        placement.seg_dist(*a, *s0, *s1), placement.seg_dist(*e, *s0, *s1),
                        placement.seg_dist(*s0, *a, *e), placement.seg_dist(*s1, *a, *e))) - u(o.GetWidth()) / 2 - cl
                else:
                    continue
                room = min(room, d)
            for f in b.GetFootprints():
                for p in f.Pads():
                    if p.GetNetname() == net or not p.IsOnLayer(t.GetLayer()):
                        continue
                    bb = p.GetBoundingBox()
                    r = (u(bb.GetLeft()), u(bb.GetTop()), u(bb.GetRight()), u(bb.GetBottom()))
                    cl = link.clearance(b, net, p.GetNetname()) + 0.02
                    for g in (x / 20 for x in range(0, 41)):  # how far until the grown box touches the segment
                        if placement.rect_seg_dist((r[0] - g, r[1] - g, r[2] + g, r[3] + g), a, e) == 0.0:
                            room = min(room, g - cl)
                            break
            # room is now the free distance from the centreline after clearance
            for d in b.GetDrawings():  # the board's own holes (Edge.Cuts circles)
                if d.GetLayer() == K.Edge_Cuts and d.GetShapeStr() == "Circle":
                    c = (u(d.GetCenter().x), u(d.GetCenter().y))
                    room = min(room, placement.seg_dist(*c, *a, *e) - u(d.GetRadius()) - 0.3)
            w = max(u(t.GetWidth()), min(target, int(2 * room * 10) / 10))
            if w > u(t.GetWidth()):
                t.SetWidth(mm(w))
                out[(net, b.GetLayerName(t.GetLayer()), round(w, 1))] = out.get((net, b.GetLayerName(t.GetLayer()), round(w, 1)), 0) + 1
    return out


# copper to board edge, mm. JLC's V-cut rule is 0.4 mm, and batch 1 came back
# panelised with V-cut rails on the top and bottom edges (upstream's 0.2 left the
# GND pours 0.25 mm from the cut).
EDGE_CLEARANCE = 0.5


def edge_trim(b, clear=EDGE_CLEARANCE):
    """Narrow (never move) any track closer than `clear` to the board outline,
    in 0.01 mm steps until it clears, to no less than 0.15 mm. Only
    upstream's hand-routed PASS_24 run along the top edge needs it (0.498 mm,
    with PASS_26 at exactly the 0.2 mm clearance beside it). Returns the count."""
    # DRC measures to the outline's centre line: the Edge.Cuts rectangle itself
    r = [d for d in b.GetDrawings() if d.GetLayer() == K.Edge_Cuts and d.GetShapeStr() == "Rect"]
    assert len(r) == 1, "edge_trim expects one Edge.Cuts rectangle"
    s0, s1 = r[0].GetStart(), r[0].GetEnd()
    x0, y0, x1, y1 = min(s0.x, s1.x), min(s0.y, s1.y), max(s0.x, s1.x), max(s0.y, s1.y)
    n = 0
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA":
            continue
        s, f = t.GetStart(), t.GetEnd()
        gap = min(min(s.x, f.x) - x0, x1 - max(s.x, f.x), min(s.y, f.y) - y0, y1 - max(s.y, f.y)) - t.GetWidth() / 2
        short = mm(clear) - gap
        if short > 0:
            step = mm(0.01)
            w = t.GetWidth() - (2 * int(short) // step + 1) * step  # 0.01 mm steps, strictly clear
            assert w >= mm(0.15), f"edge_trim: {t.GetNetname()} would go below 0.15 mm"
            t.SetWidth(w)
            n += 1
    return n


def load_upstream(work):
    """Upstream's board, loaded beside a copy of its project with EDGE_CLEARANCE
    in it. The zone filler takes its rules from the project at load time, so
    setting the clearance on the loaded board doesn't reach the fill."""
    d = os.path.join(work, "upstream")
    os.makedirs(d, exist_ok=True)
    base = os.path.splitext(os.path.basename(UPSTREAM))[0]
    shutil.copy(UPSTREAM, os.path.join(d, base + ".kicad_pcb"))
    with open(os.path.join(PCB_FILES, base + ".kicad_pro")) as fh:
        pro = json.load(fh)
    pro["board"]["design_settings"]["rules"]["min_copper_edge_clearance"] = EDGE_CLEARANCE
    with open(os.path.join(d, base + ".kicad_pro"), "w") as fh:
        json.dump(pro, fh, indent=2)
    return K.LoadBoard(os.path.join(d, base + ".kicad_pcb"))


def edge_gap(b, p, r):
    """Clearance (IU) from a disc (centre p, radius r) to the Edge.Cuts rectangle
    and circles (the screw holes), measured as DRC does, to their centre lines."""
    gaps = []
    for d in b.GetDrawings():
        if d.GetLayer() != K.Edge_Cuts:
            continue
        if d.GetShapeStr() == "Rect":
            s0, s1 = d.GetStart(), d.GetEnd()
            gaps.append(min(p.x - min(s0.x, s1.x), max(s0.x, s1.x) - p.x, p.y - min(s0.y, s1.y), max(s0.y, s1.y) - p.y) - r)
        elif d.GetShapeStr() == "Circle":
            c = d.GetCenter()
            gaps.append(math.hypot(p.x - c.x, p.y - c.y) - d.GetRadius() - r)
    return min(gaps)


def relocate_edge_vias(b, z, clear=EDGE_CLEARANCE):
    """Re-place each GND via closer than `clear` to the board edge or a screw
    hole (upstream had a row 0.40 mm off the bottom edge) at the nearest
    via_spot, which sits wholly in the GND fill and so clears the edge. Needs
    a fresh fill. Returns the count; a non-GND via that close is an error."""
    bad = [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and edge_gap(b, t.GetPosition(), t.GetWidth(K.F_Cu) / 2) < mm(clear)]
    assert all(t.GetNetname() == "GND" for t in bad), [t.GetNetname() for t in bad if t.GetNetname() != "GND"]
    spots = [K.VECTOR2I(t.GetPosition().x, t.GetPosition().y) for t in bad]  # copy out before deleting
    for t in bad:
        b.Delete(t)
    for p in spots:
        q = via_spot(z, p, 1.0)
        assert q is not None, f"relocate_edge_vias: no spot near ({K.ToMM(p.x):.2f}, {K.ToMM(p.y):.2f})"
        add_via(b, "GND", q)
    if bad:
        fill(b)
    return len(bad)


def save(b, out):
    os.makedirs(out, exist_ok=True)
    b.Save(os.path.join(out, "harness_box.kicad_pcb"))
    pro = os.path.join(out, "harness_box.kicad_pro")
    shutil.copy(os.path.join(PCB_FILES, "Passthrough_HarnessBox_Final.kicad_pro"), pro)
    with open(pro) as fh:
        d = json.load(fh)
    d["board"]["design_settings"]["rules"]["min_copper_edge_clearance"] = EDGE_CLEARANCE
    with open(pro, "w") as fh:
        json.dump(d, fh, indent=2)
    write_lib_table(out)


def build(out, work, route=True):
    b = load_upstream(work)
    nl = Netlist.load(NET)
    r = renet.renet(b, NET)
    print({k: v for k, v in r.items() if k != "log"}, *r["log"], sep="\n  ")
    swap_footprints(b, nl)
    place(b, nl)
    keys = trunk_keys(b)  # before the links and freerouting add VIN copper of their own
    lay_routes(b)
    for ref, num in routes.LINKS:
        print("  link", link.link(b, ref, num))
    for a, z, w in routes.THT_LINKS:
        print("  link", link.tht_link(b, a, z, w))
    z = gnd_zone(b)
    if route:
        autoroute(b, work)
    print(f"  widened: {widen(b, keys)}")
    board_texts(b)
    print(f"  tracks narrowed off the edge: {edge_trim(b)}")
    fill(b)
    print(f"  GND vias moved off the edge: {relocate_edge_vias(b, z)}")
    return_vias(b, z)
    left = stitch(b, z)
    print(f"  grid stitching vias: {stitch_grid(b, z)}")
    print(f"  refs moved to F.Fab: {silk_cleanup(b)}")
    print(f"  GND groups not joined by vias/THT (DRC judges track links): {left}")
    save(b, out)
    return b


def drop_stubs(pcb, js):
    """Delete exactly the tracks DRC called dangling, when they are under 0.1 mm."""
    with open(js) as fh:
        d = json.load(fh)
    spots = [(i["pos"]["x"], i["pos"]["y"]) for x in d["violations"] if x["type"] == "track_dangling" for i in x["items"]]
    b = K.LoadBoard(pcb)
    n = 0
    vias = [v for v in b.GetTracks() if v.GetClass() == "PCB_VIA"]
    for t in list(b.GetTracks()):
        if t.GetClass() == "PCB_TRACK" and t.GetLength() < mm(0.1):
            p = t.GetStart()
            if not any(abs(K.ToMM(p.x) - x) < 0.01 and abs(K.ToMM(p.y) - y) < 0.01 for x, y in spots):
                continue
            # the stub bridged a same-net track end that stops just off a via's centre:
            # snap those ends onto the centre, then drop the stub
            for v in vias:
                if v.GetNetCode() == t.GetNetCode() and v.HitTest(t.GetStart(), 0):
                    c = v.GetPosition()
                    for o in b.GetTracks():
                        if o.GetClass() != "PCB_TRACK" or o is t or o.GetNetCode() != t.GetNetCode():
                            continue
                        for get, put in ((o.GetStart, o.SetStart), (o.GetEnd, o.SetEnd)):
                            q = get()
                            if (q.x - c.x) ** 2 + (q.y - c.y) ** 2 <= mm(0.1) ** 2:
                                put(c)
            b.Delete(t)
            n += 1
    fill(b)
    b.Save(pcb)
    return n


def build_valid(out, tries=4):
    """freerouting isn't deterministic: build until DRC reports nothing at all
    (errors, warnings, unconnected), at most `tries` times. What must
    reproduce is validity, not bytes; check_layout.sh re-checks the result."""
    work = tempfile.mkdtemp(prefix="harness_box_build_")
    stage = os.path.join(work, "board")
    for i in range(1, tries + 1):
        build(stage, work)
        pcb = os.path.join(stage, "harness_box.kicad_pcb")
        v, unconnected = drc(pcb, os.path.join(work, "drc.json"))
        if v.get("track_dangling"):  # freerouting leaves the odd sub-0.1 mm stub in a via
            n = drop_stubs(pcb, os.path.join(work, "drc.json"))
            print(f"  removed {n} dangling stubs under 0.1 mm, re-checking")
            v, unconnected = drc(pcb, os.path.join(work, "drc.json"))
        print(f"try {i}: DRC {dict(v) or 0}, unconnected {unconnected}")
        if not v and not unconnected:
            os.makedirs(out, exist_ok=True)
            for f in ("harness_box.kicad_pcb", "harness_box.kicad_pro"):
                shutil.copy(os.path.join(stage, f), os.path.join(out, f))
            write_lib_table(out)  # its paths are relative to where the board lands
            shutil.rmtree(work)
            return True
    print(f"no valid board; last try's files in {work}")
    return False


def _edge_trim_selftest():
    """A 0.2 mm track 0.498 mm from the outline (upstream's PASS_24 case) narrows
    to 0.19 mm; one 1 mm in is untouched."""
    b = K.BOARD()
    r = K.PCB_SHAPE(b, K.SHAPE_T_RECT)
    r.SetLayer(K.Edge_Cuts)
    r.SetStart(K.VECTOR2I(0, 0))
    r.SetEnd(K.VECTOR2I(mm(80), mm(40)))
    b.Add(r)
    for y in (0.598, 1.6):
        t = K.PCB_TRACK(b)
        t.SetStart(K.VECTOR2I(mm(10), mm(y)))
        t.SetEnd(K.VECTOR2I(mm(30), mm(y)))
        t.SetWidth(mm(0.2))
        b.Add(t)
    n = edge_trim(b)
    w = sorted(round(K.ToMM(t.GetWidth()), 3) for t in b.GetTracks())
    assert n == 1 and w == [0.19, 0.2], (n, w)
    print("edge_trim self-test ok")
    # a GND via 0.40 mm off the committed board's bottom edge moves to a legal spot
    b = K.LoadBoard(os.path.join(HERE, "harness_box.kicad_pcb"))
    z = [z for z in b.Zones() if z.GetNetname() == "GND"][0]
    assert relocate_edge_vias(b, z) == 0
    add_via(b, "GND", K.VECTOR2I(mm(117.2), mm(111.8005)))
    assert relocate_edge_vias(b, z) == 1
    assert all(edge_gap(b, v.GetPosition(), v.GetWidth(K.F_Cu) / 2) >= mm(EDGE_CLEARANCE)
               for v in b.GetTracks() if v.GetClass() == "PCB_VIA")
    print("relocate_edge_vias self-test ok")


if __name__ == "__main__" and sys.argv[1:2] == ["--selftest"]:
    _edge_trim_selftest()
elif __name__ == "__main__":
    sys.exit(0 if build_valid(sys.argv[1] if len(sys.argv) > 1 else HERE) else 1)
