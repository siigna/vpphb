"""Write J1-J4's footprints, minus the F.Silkscreen items that leave the board
(upstream's connector outlines overhang the edge: DRC silk_edge_clearance), to
board/footprints/harness_box.pretty.

    kicad-python trim_edge_silk.py UPSTREAM.kicad_pcb OUT.pretty

An item is dropped when its bounding box reaches within 0.1 mm of the board
outline's bounding box (the outline is a rectangle). J3/J4 share a footprint:
an item dropped from either instance is dropped from the library copy.
"""
import os
import sys

import pcbnew as K

b = K.LoadBoard(sys.argv[1])
out = sys.argv[2]
os.makedirs(out, exist_ok=True)
e = b.GetBoardEdgesBoundingBox()
m = K.FromMM(0.1)
x0, y0, x1, y1 = e.GetLeft() + m, e.GetTop() + m, e.GetRight() - m, e.GetBottom() - m
drop = {}  # footprint name -> indices of silk items to drop
fps = {}
for fp in b.GetFootprints():
    if fp.GetReference() not in ("J1", "J2", "J3", "J4"):
        continue
    name = fp.GetFPID().GetLibItemName().wx_str()
    fps[name] = (fp.GetFPID().GetLibNickname().wx_str(), name)
    for i, g in enumerate(fp.GraphicalItems()):
        if g.GetLayer() != K.F_SilkS:
            continue
        bb = g.GetBoundingBox()
        if bb.GetLeft() < x0 or bb.GetTop() < y0 or bb.GetRight() > x1 or bb.GetBottom() > y1:
            drop.setdefault(name, set()).add(i)
io = K.PCB_IO_MGR.FindPlugin(K.PCB_IO_MGR.KICAD_SEXP)
here = os.path.dirname(os.path.abspath(sys.argv[1]))
for name, (nick, _) in sorted(fps.items()):
    lib = K.FootprintLoad(os.path.join(here, nick + ".pretty"), name)
    items = list(lib.GraphicalItems())
    for i in sorted(drop.get(name, ()), reverse=True):
        lib.Remove(items[i])
    io.FootprintSave(out, lib)
    print(f"{name}: dropped {len(drop.get(name, ()))} silk items")
