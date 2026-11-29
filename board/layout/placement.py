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
}

# --search on the re-netted board, 2026-11-28 (before the search avoided silk),
# except C2. Kept over the silk-aware search's answer, which moved R1/D7/R5
# 9-18 mm from their pads; text that lands on them goes to F.Fab (build.silk_cleanup).
PLACED = {
    "C1": (140.7, 77.6, 0),
    # the silk-aware search's spot: between U1 and U2 there is no room clear of
    # both courtyards, the VSW bridge diagonal and U1's "*" mark
    "C2": (134.7, 85.0, 180),
    "D6": (143.5, 75.5, 90),
    "R1": (146.5, 96.5, 180),
    "D7": (136.0, 99.0, 270),
    "R5": (134.5, 89.3, 90),
}

CLEAR = 0.3  # mm from a new part's pads/courtyard to other nets' F-side copper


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
    for h in b.GetDrawings():  # mounting holes are Edge.Cuts circles
        if h.GetLayer() == K.Edge_Cuts and h.GetShapeStr() == "Circle":
            c, r = h.GetCenter(), mm(h.GetRadius())
            rects.append(("-", (mm(c.x) - r, mm(c.y) - r, mm(c.x) + r, mm(c.y) + r)))
    pad_at = {(fp.GetReference(), p.GetNumber()): (mm(p.GetPosition().x), mm(p.GetPosition().y))
              for fp in b.GetFootprints() for p in fp.Pads()}
    placed = []
    out = {}
    for ref, (lib, name, (ax, ay), near) in NEW.items():
        fp = load_footprint(lib, name)
        pins = {p: n for n, nodes in nl.nets.items() for r, p in nodes if r == ref}
        best = None
        for rot in (0, 90, 180, 270):
            fp.SetOrientationDegrees(rot)
            for ix in range(-16, 17):
                for iy in range(-16, 17):
                    x, y = ax + ix * 0.5, ay + iy * 0.5
                    fp.SetPosition(K.VECTOR2I(K.FromMM(x), K.FromMM(y)))
                    cb = fp.GetCourtyard(K.F_CrtYd).BBox() if fp.GetCourtyard(K.F_CrtYd).OutlineCount() else fp.GetBoundingBox(False)
                    c = (mm(cb.GetLeft()), mm(cb.GetTop()), mm(cb.GetRight()), mm(cb.GetBottom()))
                    if c[0] < ex0 or c[1] < ey0 or c[2] > ex1 or c[3] > ey1:
                        continue
                    if any(c[0] < o[2] and o[0] < c[2] and c[1] < o[3] and o[1] < c[3] for o in crt + placed + silk):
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
                            score += math.hypot(mm(q.x) - pad_at[t][0], mm(q.y) - pad_at[t][1])
                    if ok and (best is None or score < best[0]):
                        best = (score, round(x, 2), round(y, 2), rot, c)
        if best is None:
            print(f"{ref}: no free spot near ({ax}, {ay})")
            continue
        placed.append(best[4])
        out[ref] = best[1:4]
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
