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


def widest(b, net, src, dst):
    """Widest-path bottleneck (mm) over net's copper from pad src to pad dst."""
    import heapq
    items = [t for t in b.GetTracks() if t.GetNetname() == net]
    pd = pads(b)
    nodes = [("t", t) for t in items] + [("p", k) for k, p in pd.items() if p.GetNetname() == net]

    def obj(n):
        return n[1] if n[0] == "t" else pd[n[1]]

    def w(n):
        if n[0] == "p":
            return 99.0
        t = n[1]
        return mm(t.GetWidth(K.F_Cu)) if t.GetClass() == "PCB_VIA" else mm(t.GetWidth())

    def ends(n):
        o = obj(n)
        if n[0] == "p" or o.GetClass() == "PCB_VIA":
            return [o.GetPosition()]
        return [o.GetStart(), o.GetEnd()]
    adj = {i: [j for j in range(len(nodes)) if j != i and (
        any(obj(nodes[j]).HitTest(p, 0) for p in ends(nodes[i])) or any(obj(nodes[i]).HitTest(p, 0) for p in ends(nodes[j])))]
        for i in range(len(nodes))}
    s = nodes.index(("p", src))
    best, q = {s: 99.0}, [(-99.0, s)]
    while q:
        bw, i = heapq.heappop(q)
        for j in adj[i]:
            nw = min(-bw, w(nodes[j]))
            if nw > best.get(j, -1):
                best[j] = nw
                heapq.heappush(q, (-nw, j))
    return best.get(nodes.index(("p", dst)), 0.0)


VBUS = [("J1", p) for p in ("A4", "A9", "B4", "B9")]


def check_vin_path(b, nl=None):
    """SPEC.md round 1: the comma's supply J2.4 -> J1 VBUS is widened. Its
    narrowest point to every VBUS pin is >= 0.4 mm (the pin fan-out), and to
    the best pin >= 0.5 mm (upstream's whole path was 0.4-0.5 mm on In2 at
    0.5 oz; a rebuild must not come back narrower)."""
    f = []
    ws = {p: widest(b, "VIN", ("J2", "4"), p) for p in VBUS}
    for p, w in ws.items():
        if w < 0.4:
            f.append(f"VIN J2.4 -> {p[0]}.{p[1]}: narrowest point {w:.2f} mm, under 0.4")
    if max(ws.values()) < 0.5:
        f.append(f"VIN J2.4 -> J1 VBUS: best path's narrowest point {max(ws.values()):.2f} mm, under 0.5")
    return f


def check_batt_path(b, nl=None):
    """Review round 2: the VCU's +30 (pin 26) passes J3.26 -> J4.26 with a path
    at least 1.0 mm wide (upstream's alone was 0.2 mm, about 0.7 A)."""
    w = widest(b, "PASS_26", ("J3", "26"), ("J4", "26"))
    return [] if w >= 1.0 else [f"+30 J3.26 -> J4.26: widest path {w:.2f} mm, under 1.0"]


def check_thermal(b, nl=None):
    """Review round 1: through-hole GND pads get thermal reliefs (four solid
    planes starve the joint); SMD pads stay solid."""
    z = [z for z in b.Zones() if z.GetNetname() == "GND"]
    if not z or z[0].GetPadConnection() != K.ZONE_CONNECTION_THT_THERMAL:
        return ["GND pour doesn't use through-hole-only thermal reliefs"]
    return []


# SMD GND pads of the parts SPEC.md added: each needs its own via (a pad walled
# in by traces otherwise leaves its patch of pour isolated; review round 1)
NEW_GND = [("C1", "2"), ("C2", "2"), ("D6", "2"), ("D7", "2"), ("Q2", "2"), ("Q3", "2"), ("Q4", "2"),
           ("R10", "2"), ("R13", "2")]


def check_new_gnd_vias(b, nl=None):
    f = []
    pd = pads(b)
    vias = [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() == "GND"]
    tracks = [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK" and t.GetNetname() == "GND"]
    for key in NEW_GND:
        p = pd.get(key)
        if p is None or p.GetNetname() != "GND":
            f.append(f"{key[0]}.{key[1]} is not a GND pad")
            continue
        ok = False
        for t in tracks:
            for a, e in ((t.GetStart(), t.GetEnd()), (t.GetEnd(), t.GetStart())):
                if p.HitTest(a, 0) and any(v.HitTest(e, 0) and math.hypot(mm(v.GetPosition().x - p.GetPosition().x),
                                                                           mm(v.GetPosition().y - p.GetPosition().y)) <= 3.0 for v in vias):
                    ok = True
        if not ok:
            f.append(f"{key[0]}.{key[1]} has no GND via of its own (a track from the pad to a via within 3 mm)")
    return f


def check_silk(b, nl=None):
    """Board texts print (>= 0.15 mm lines, JLC's minimum), and upstream's
    back labels no longer call the VCU's +30 '12v' or its sensor ground 'GND'."""
    f = []
    for d in b.GetDrawings():
        if d.GetClass() != "PCB_TEXT" or d.GetLayer() not in (K.F_SilkS, K.B_SilkS):
            continue
        if mm(d.GetTextThickness()) < 0.149:
            f.append(f"text {d.GetText().strip()!r}: line {mm(d.GetTextThickness()):.2f} mm, under 0.15")
        if d.GetLayer() == K.B_SilkS and d.GetText().strip() in ("12v", "GND"):
            f.append(f"back text {d.GetText().strip()!r} by J3: names the VCU's +30 / sensor ground as power")
    return f


CHECKS = [check_parity, check_plane, check_return_vias, check_vin_path, check_batt_path, check_thermal, check_new_gnd_vias, check_silk]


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
