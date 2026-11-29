"""Board-level checks on the routed PCB (SPEC.md Phase 3). DRC itself runs in
check_layout.sh; these cover what DRC doesn't know about.

    kicad-python layout.py harness_box.kicad_pcb [harness_box.net]

Written from SPEC.md and the review blockers, not from layout/build.py. Each
check returns a list of failure strings; empty = pass.
"""

import math
import os
import sys

import pcbnew as K

from netlist import Netlist

HERE = os.path.dirname(os.path.abspath(__file__))
NET = os.path.join(HERE, "..", "out", "harness_box.net")
mm = K.ToMM


def pads(b):
    return {(f.GetReference(), p.GetNumber()): p for f in b.GetFootprints() for p in f.Pads() if p.GetNumber()}


def check_parity(b, nl):
    """The board is the netlist: same parts, same footprints, every pad on its
    netlist net (unconnected pins on none)."""
    f = []
    refs = {fp.GetReference() for fp in b.GetFootprints()}
    if refs != set(nl.comps):
        f.append(f"parts: board only {sorted(refs - set(nl.comps))}, netlist only {sorted(set(nl.comps) - refs)}")
    for fp in b.GetFootprints():
        c = nl.comps.get(fp.GetReference())
        if c and fp.GetFPID().GetUniStringLibId() != c["footprint"]:
            f.append(f"{fp.GetReference()}: footprint {fp.GetFPID().GetUniStringLibId()}, netlist {c['footprint']}")
    want = {(r, p): n for n, nodes in nl.nets.items() for r, p in nodes}
    for key, p in sorted(pads(b).items()):
        if key[0] not in nl.comps:
            continue
        got, exp = p.GetNetname() or None, want.get(key)
        if exp is not None and len(nl.nets[exp]) == 1:
            exp = None  # single-pin net: unconnected on the board
        if got != exp and not (got and got.startswith("unconnected-") and exp is None):
            f.append(f"{key[0]}.{key[1]}: board net {got}, netlist {exp}")
    return f


def check_plane(b, nl=None):
    """In1 is the GND plane: no other net's copper on it, and a GND pour there."""
    f = [f"{t.GetNetname()} track on In1 at ({mm(t.GetStart().x):.2f}, {mm(t.GetStart().y):.2f})"
         for t in b.GetTracks() if t.GetClass() != "PCB_VIA" and t.GetLayer() == K.In1_Cu and t.GetNetname() != "GND"]
    for lay, why in ((K.In1_Cu, "the plane"), (K.In2_Cu, "review blocker 5: B.Cu's reference")):
        if not any(z.GetNetname() == "GND" and z.IsOnLayer(lay) for z in b.Zones()):
            f.append(f"no GND pour on {b.GetLayerName(lay)} ({why})")
    return f


def check_return_vias(b, nl=None):
    """D1's GND pad has a GND via within 2 mm (review blocker 4; upstream's Final
    board already met it). No via sits in a pad (solder wicks down it)."""
    f = []
    vias = [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA"]
    d1 = pads(b).get(("D1", "3"))
    if d1 is None or d1.GetNetname() != "GND":
        f.append("D1.3 is not a GND pad")
    else:
        q = d1.GetPosition()
        if not any(v.GetNetname() == "GND" and math.hypot(mm(v.GetPosition().x - q.x), mm(v.GetPosition().y - q.y)) <= 2.0
                   for v in vias):
            f.append("no GND via within 2 mm of D1.3")
    for v in vias:
        for key, p in pads(b).items():
            if p.GetAttribute() == K.PAD_ATTRIB_SMD and p.HitTest(v.GetPosition(), 0):
                f.append(f"via in pad {key[0]}.{key[1]}")
    return f


CHECKS = [check_parity, check_plane, check_return_vias]


def run(b, nl):
    return {c.__name__: c(b, nl) for c in CHECKS}


def main(pcb, net=NET):
    bad = 0
    for name, fails in run(K.LoadBoard(pcb), Netlist.load(net)).items():
        print(("FAIL " if fails else "ok   ") + name)
        for m in fails:
            print("     " + m)
        bad += bool(fails)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
