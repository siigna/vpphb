"""Where the parts SPEC.md added sit (Phase 3). Upstream parts keep upstream's
placement (the board is patched, not regenerated).

PLACED is data: (x, y, rotation) in KiCad board coordinates (mm), all on F.Cu.
`python3 placement.py --search BOARD.kicad_pcb` (kicad-python) proposes free
spots near each part's anchor; copy the result in and say why if hand-edited.
"""

import math
import os
import sys

# ref: (library nickname, footprint, search centre, {pin: pads it should sit near})
NEW = {
    "C1": ("Capacitor_SMD", "C_0603_1608Metric", (139.7, 77.6), {"1": [("U1", "4"), ("U1", "5")]}),  # U1 V+/VL decoupling
    "C2": ("Capacitor_SMD", "C_0603_1608Metric", (139.7, 85.5), {"1": [("U2", "4"), ("U2", "5")]}),  # U2 V+/VL decoupling
    "D6": ("Diode_SMD", "D_SOD-123", (141.0, 75.0), {"1": [("U1", "4")]}),                            # VSW clamp (no room by U2)
    "R1": ("My_Components", "Rohm ESR03EZPJ102", (145.0, 92.0), {"1": [("D9", "1")], "2": [("U2", "4")]}),
    "D7": ("Diode_SMD", "D_SOD-123", (137.0, 97.5), {"1": [("Q1", "1")]}),                            # Q1 gate clamp
    "R5": ("My_Components", "Rohm ESR03EZPJ121", (134.5, 90.8), {"1": [("U2", "8")], "2": [("U1", "2")]}),
    # review round 1 (SPEC.md P12, P14)
    # the courtyard-free strip between K1 and J4, below CR1 (which is on both coil nets)
    "D10": ("Footprints", "SOD123_DIO", (161.0, 81.5), {"1": [("CR1", "1")]}),               # +15 -> coil+
    "Q2": ("Package_TO_SOT_SMD", "SOT-23", (150.0, 104.0), {"3": [("K1", "1")]}),            # coil- switch (linked over In2)
    "R9": ("Resistor_SMD", "R_0603_1608Metric", (161.0, 99.0), {"2": [("Q2", "1")]}),
    "R10": ("Resistor_SMD", "R_0603_1608Metric", (161.0, 105.5), {"1": [("Q2", "1")]}),
    "R11": ("Resistor_SMD", "R_0603_1608Metric", (135.5, 78.5), {"1": [("R2", "1")], "2": [("U1", "6")]}),
    "Q3": ("Package_TO_SOT_SMD", "SOT-23", (133.0, 78.0), {"3": [("R11", "2")]}),
    "R12": ("Resistor_SMD", "R_0603_1608Metric", (131.0, 76.5), {"2": [("Q3", "1")]}),
    "R13": ("Resistor_SMD", "R_0603_1608Metric", (130.5, 85.0), {"1": [("Q3", "1")]}),  # off the J3 traces (ALLOW)
    "Q4": ("Package_TO_SOT_SMD", "SOT-23", (133.0, 97.0), {"1": [("Q1", "1")]}),             # gate on Q1's IGN/2
}

# --search on the re-netted board, 2026-11-28 (before the search avoided silk),
# except C2. Kept over the silk-aware search's answer, which moved R1/D7/R5
# 9-18 mm from their pads; text that lands on them goes to F.Fab (build.silk_cleanup).
# optional: a part's centre must stay inside this box (x0, y0, x1, y1), mm
ALLOW = {
    # right of the trace pocket beside J3, where their GND pads' vias have room
    "Q3": (130.0, 70.0, 184.0, 112.0),
    "R13": (130.0, 70.0, 184.0, 112.0),
}

PLACED = {
    "C1": (140.7, 77.6, 0),
    # the silk-aware search's spot: between U1 and U2 there is no room clear of
    # both courtyards, the VSW bridge diagonal and U1's "*" mark
    "C2": (134.7, 85.0, 180),
    "D6": (143.5, 75.5, 90),
    "R1": (146.5, 96.5, 180),
    "D7": (136.0, 99.0, 270),
    "R5": (134.5, 89.3, 90),
    # review round 1 (SPEC.md P12, P14): --search, 2026-11-29, with the parts above,
    # routes.py and the lid's screw bosses (BOSS_R) as obstacles. Near K1's coil only the K1-J4 strip and below K1
    # are free of courtyards; the coil carries 15 mA, so the longer runs don't matter
    "D10": (161.5, 89.0, 270),
    # re-placed 2026-11-29 after enclosure.py found them under the lid's bosses
    "Q2": (161.0, 102.5, 90),
    "R9": (160.0, 106.0, 90),
    "R10": (162.0, 106.0, 270),
    "Q3": (130.0, 87.5, 90),    # ALLOW: out of the trace pocket by J3
    "R13": (134.5, 76.5, 90),   # ALLOW: same
    "R11": (137.5, 77.5, 0),
    "R12": (137.5, 75.0, 180),
    "Q4": (130.5, 92.0, 180),
}

CLEAR = 0.3  # mm from a new part's pads/courtyard to other nets' F-side copper
SPAN = 24  # search +-SPAN * 0.5 mm round each centre
# keep every part off the lid's screw bosses: Ø7.0 round each board hole
# (board/checks/enclosure.py measures them) plus its 0.3 mm margin
BOSS_R = 3.5 + 0.3


def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def crosses(p, q, r, s):
    def o(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    return o(p, q, r) * o(p, q, s) < 0 and o(r, s, p) * o(r, s, q) < 0


def rect_seg_dist(r, a, b):
    x0, y0, x1, y1 = r
    if x0 <= a[0] <= x1 and y0 <= a[1] <= y1 or x0 <= b[0] <= x1 and y0 <= b[1] <= y1:
        return 0.0
    edges = [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))]
    if any(crosses(a, b, e0, e1) for e0, e1 in edges):  # passes through without an end inside
        return 0.0
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    d = min(seg_dist(cx, cy, *a, *b) for cx, cy in corners)
    for (cx, cy), (ex, ey) in zip(corners, corners[1:] + corners[:1]):
        d = min(d, seg_dist(*a, cx, cy, ex, ey), seg_dist(*b, cx, cy, ex, ey))
    return d


def search(board_path, net_path):
    import pcbnew as K
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "checks"))
    from netlist import Netlist
    from fplib import load_footprint

    mm = K.ToMM
    b = K.LoadBoard(board_path)
    nl = Netlist.load(net_path)
    import build  # parts already placed, and the fixed routes, are obstacles
    build.place(b, nl, only=[r for r in PLACED if r in NEW])
    build.lay_routes(b)
    edge = b.GetBoardEdgesBoundingBox()
    ex0, ey0 = mm(edge.GetX()) + 1.0, mm(edge.GetY()) + 1.0
    ex1, ey1 = ex0 + mm(edge.GetWidth()) - 2.0, ey0 + mm(edge.GetHeight()) - 2.0
    segs, rects, crt = [], [], []  # (net, ...) obstacles on the F side
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA":
            p = t.GetPosition()
            segs.append((t.GetNetname(), (mm(p.x), mm(p.y)), (mm(p.x), mm(p.y)), mm(t.GetWidth(K.F_Cu)) / 2))
        elif t.GetLayer() == K.F_Cu:
            s, e = t.GetStart(), t.GetEnd()
            segs.append((t.GetNetname(), (mm(s.x), mm(s.y)), (mm(e.x), mm(e.y)), mm(t.GetWidth()) / 2))
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.IsOnLayer(K.F_Cu) or p.GetAttribute() == K.PAD_ATTRIB_NPTH:
                bb = p.GetBoundingBox()
                rects.append((p.GetNetname() or "-", (mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom()))))
        cb = fp.GetCourtyard(K.F_CrtYd).BBox() if fp.GetCourtyard(K.F_CrtYd).OutlineCount() else fp.GetBoundingBox(False)
        crt.append((mm(cb.GetLeft()), mm(cb.GetTop()), mm(cb.GetRight()), mm(cb.GetBottom())))
    silk = []  # other parts' visible F.Silkscreen (text and lines): keep our courtyard off it
    for fp in b.GetFootprints():
        items = list(fp.GraphicalItems()) + [f for f in fp.GetFields() if f.IsVisible()]
        for it in items:
            if it.GetLayer() == K.F_SilkS:
                bb = it.GetBoundingBox()
                silk.append((mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom())))
    for h in b.GetDrawings():  # the screw holes are Edge.Cuts circles; the lid's bosses press round them
        if h.GetLayer() == K.Edge_Cuts and h.GetShapeStr() == "Circle":
            c, r = h.GetCenter(), BOSS_R
            crt.append((mm(c.x) - r, mm(c.y) - r, mm(c.x) + r, mm(c.y) + r))
    pad_at = {(fp.GetReference(), p.GetNumber()): (mm(p.GetPosition().x), mm(p.GetPosition().y))
              for fp in b.GetFootprints() for p in fp.Pads()}
    placed = []
    out = {}
    for ref, (lib, name, (ax, ay), near) in NEW.items():
        if ref in PLACED:
            continue
        fp = load_footprint(lib, name)
        pins = {p: n for n, nodes in nl.nets.items() for r, p in nodes if r == ref}
        best = None
        why = {"edge": 0, "courtyard": 0, "silk": 0, "copper": 0}
        for rot in (0, 90, 180, 270):
            fp.SetOrientationDegrees(rot)
            for ix in range(-SPAN, SPAN + 1):
                for iy in range(-SPAN, SPAN + 1):
                    x, y = ax + ix * 0.5, ay + iy * 0.5
                    if ref in ALLOW and not (ALLOW[ref][0] <= x <= ALLOW[ref][2] and ALLOW[ref][1] <= y <= ALLOW[ref][3]):
                        continue
                    fp.SetPosition(K.VECTOR2I(K.FromMM(x), K.FromMM(y)))
                    cb = fp.GetCourtyard(K.F_CrtYd).BBox() if fp.GetCourtyard(K.F_CrtYd).OutlineCount() else fp.GetBoundingBox(False)
                    c = (mm(cb.GetLeft()), mm(cb.GetTop()), mm(cb.GetRight()), mm(cb.GetBottom()))
                    if c[0] < ex0 or c[1] < ey0 or c[2] > ex1 or c[3] > ey1:
                        why["edge"] += 1
                        continue
                    if any(c[0] < o[2] and o[0] < c[2] and c[1] < o[3] and o[1] < c[3] for o in crt + placed):
                        why["courtyard"] += 1
                        continue
                    if any(c[0] < o[2] and o[0] < c[2] and c[1] < o[3] and o[1] < c[3] for o in silk):
                        why["silk"] += 1
                        continue
                    ok, score = True, 0.0
                    for p in fp.Pads():
                        net = pins.get(p.GetNumber(), "")
                        bb = p.GetBoundingBox()
                        r = (mm(bb.GetLeft()) - CLEAR, mm(bb.GetTop()) - CLEAR, mm(bb.GetRight()) + CLEAR, mm(bb.GetBottom()) + CLEAR)
                        if any(n != net and rect_seg_dist(r, a, e) < w for n, a, e, w in segs) or \
                           any(n != net and r[0] < o[2] and o[0] < r[2] and r[1] < o[3] and o[1] < r[3] for n, o in rects):
                            ok = False
                            break
                        q = p.GetPosition()
                        for t in near.get(p.GetNumber(), ()):
                            if t in pad_at:  # a target not placed yet doesn't count
                                score += math.hypot(mm(q.x) - pad_at[t][0], mm(q.y) - pad_at[t][1])
                    if not ok:
                        why["copper"] += 1
                    if ok and (best is None or score < best[0]):
                        best = (score, round(x, 2), round(y, 2), rot, c)
        if best is None:
            print(f"{ref}: no free spot near ({ax}, {ay}); rejected by {why}")
            continue
        placed.append(best[4])
        out[ref] = best[1:4]
        fp.SetOrientationDegrees(best[3])  # its pads become targets for the parts after it
        fp.SetPosition(K.VECTOR2I(K.FromMM(best[1]), K.FromMM(best[2])))
        for p in fp.Pads():
            pad_at[(ref, p.GetNumber())] = (mm(p.GetPosition().x), mm(p.GetPosition().y))
            bb = p.GetBoundingBox()
            rects.append((pins.get(p.GetNumber(), "-") or "-", (mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom()))))
        print(f'    "{ref}": ({best[1]}, {best[2]}, {best[3]}),  # score {best[0]:.1f} mm')
    return out


if __name__ == "__main__":
    if sys.argv[1:2] == ["--search"]:
        search(sys.argv[2], sys.argv[3])


def _selftest():
    r = (143.1, 92.1, 144.9, 93.6)
    assert rect_seg_dist(r, (144.3, 86.0), (144.3, 99.0)) == 0.0   # straight through (the D6 miss)
    assert rect_seg_dist(r, (144.0, 92.5), (150.0, 92.5)) == 0.0   # one end inside
    assert abs(rect_seg_dist(r, (146.0, 80.0), (146.0, 99.0)) - 1.1) < 1e-9
    assert abs(rect_seg_dist(r, (140.0, 92.5), (140.0, 92.5)) - 3.1) < 1e-9  # a via
    print("placement geometry self-test ok")


if __name__ == "__main__" and sys.argv[1:2] == ["--selftest"]:
    _selftest()
