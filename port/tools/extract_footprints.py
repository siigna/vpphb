"""Write each distinct footprint embedded in a .kicad_pcb to <out>.pretty, at origin, unrotated.
Run with leaf-gw's `kicad-python`. Instances sharing a footprint were checked identical in copper (only text positions differ)."""
import sys, os, pcbnew
board = pcbnew.LoadBoard(sys.argv[1]); out = sys.argv[2]
os.makedirs(out, exist_ok=True)
seen = {}
for fp in board.GetFootprints():
    lib, name = fp.GetFPID().GetLibNickname().wx_str(), fp.GetFPID().GetLibItemName().wx_str()
    c = pcbnew.FOOTPRINT(fp)
    if c.IsFlipped(): c.Flip(c.GetPosition(), pcbnew.FLIP_DIRECTION_TOP_BOTTOM)
    c.SetOrientationDegrees(0); c.SetPosition(pcbnew.VECTOR2I(0, 0))
    c.SetReference("REF**")
    seen.setdefault((lib, name), []).append(fp.GetReference())
    if len(seen[(lib, name)]) == 1:
        pcbnew.PCB_IO_MGR.FindPlugin(pcbnew.PCB_IO_MGR.KICAD_SEXP).FootprintSave(out, c)
for (lib, name), refs in sorted(seen.items()): print(f"{lib}:{name}  <- {','.join(refs)}")
