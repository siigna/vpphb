"""Safety-net checks on the generated netlist (SPEC.md "Automated checks").

Written from SPEC.md and the datasheets, not imported from the schematic code,
so a wrong schematic can't also bend the check. Each check returns a list of
failure strings; empty = pass.

    python3 safety.py harness_box.net
"""

import sys

from netlist import Netlist

K1 = {"COM_P": "13", "NC_P": "11", "NO_P": "9", "COM_N": "4", "NC_N": "6", "NO_N": "8", "COIL_A": "16", "COIL_B": "1"}  # Omron K046-E1-06 p4
SW = {"COM": "1", "NC": "2", "GND": "3", "V+": "4", "VL": "5", "IN": "6", "V-": "7", "NO": "8"}  # Vishay 76432 p1
FET = {"G": "1", "S": "2", "D": "3"}  # DMN3200U SOT-23, DS31188
K, A = "1", "2"  # diodes: pin 1 = cathode

CAR_P, CAR_N, CAM_P, CAM_N = ("J3", "20"), ("J3", "19"), ("J4", "20"), ("J4", "19")
COMMA_CAR_P, COMMA_CAR_N, SBU1, SBU2 = ("J1", "A2"), ("J1", "A3"), ("J1", "A8"), ("J1", "B8")
GND, VIN = ("J2", "3"), ("J2", "4")
PLAIN = [2, 4, 11, 12, 13, 23, 24, 26, 27, 28, 29, 30, 31, 32]  # J3.n <-> J4.n and nothing else
SENSOR_GND, BATT_30, IGN_15 = ("J3", "13"), ("J3", "26"), ("J3", "25")  # VCU1 4/338.EB (VIDA)
BUS_PINS = [CAR_P, CAR_N, CAM_P, CAM_N, COMMA_CAR_P, COMMA_CAR_N, ("J1", "B11"), ("J1", "B10"), ("J3", "22"), ("J3", "21")]


def net(nl, pin):
    return nl.net_of(*pin)


def on(nl, pin, anchor):
    n = net(nl, pin)
    return n is not None and n == net(nl, anchor)


def is_mpn(nl, ref, prefix):
    return ref in nl.comps and nl.comps[ref]["fields"].get("MPN", "").startswith(prefix)


def check_bypass(nl):
    """Unpowered: K1's NC contacts join car and camera, H to H and L to L."""
    f = []
    if not is_mpn(nl, "K1", "G5V-2-H1"):
        return ["K1 is not the Omron G5V-2-H1"]
    for com, nc, car, cam, what in (("COM_P", "NC_P", CAR_P, CAM_P, "H"), ("COM_N", "NC_N", CAR_N, CAM_N, "L")):
        if not on(nl, ("K1", K1[com]), car):
            f.append(f"K1 {com} (pin {K1[com]}) is not on car-side {what} {car}")
        if not on(nl, ("K1", K1[nc]), cam):
            f.append(f"K1 {nc} (pin {K1[nc]}) is not on camera-side {what} {cam}")
    for no, comma in (("NO_P", COMMA_CAR_P), ("NO_N", COMMA_CAR_N)):
        if not on(nl, ("K1", K1[no]), comma):
            f.append(f"K1 {no} (pin {K1[no]}) is not on the comma's car side {comma}")
    return f


def fets(nl):
    """2N7002 / DMN3200U refs (SOT-23, pin 1 G, 2 S, 3 D)."""
    return [r for r, c in nl.comps.items() if c["fields"].get("MPN", "").startswith(("2N7002", "BSS123", "DMN3200U"))]


def r_value(nl, ref):
    v = nl.comps[ref]["value"].lower().replace("ohm", "").strip()
    mult = 1e3 if v.endswith("k") else 1.0
    return float(v.rstrip("k")) * mult


def gate_ok(nl, g):
    """A FET gate fed from VIN by a resistor and pulled to GND by one no larger:
    the gate sees at most VIN/2."""
    up = [r for r, a, b in resistors(nl) if {a, b} == {g, net(nl, VIN)}]
    down = [r for r, a, b in resistors(nl) if {a, b} == {g, net(nl, GND)}]
    return bool(up and down) and r_value(nl, down[0]) <= r_value(nl, up[0])


def check_coil_supply(nl):
    """K1's coil (SPEC.md P11, P12): coil+ only from +15, through a series
    diode; coil- to GND only through an NMOS gated from VIN, so with comma
    power (J2) off no +15 current reaches the box's GND. CR1 sits across the
    coil only, never across +15. Nothing under 47 kohm from +15 to GND."""
    f = []
    ign, cp, cn = IGN_15, ("K1", K1["COIL_A"]), ("K1", K1["COIL_B"])
    if on(nl, cp, ign):
        f.append("K1 coil+ is on +15 directly (no series diode)")
    series = [r for r, p in nl.nodes(*cp) if r.startswith("D") and p == K and on(nl, (r, A), ign)]
    if not series:
        f.append("no diode from +15 (anode) to K1 coil+ (cathode)")
    sw = [q for q in fets(nl) if on(nl, (q, FET["D"]), cn) and on(nl, (q, FET["S"]), GND)]
    if not sw:
        f.append("K1 coil- doesn't go to GND through an NMOS")
    elif not gate_ok(nl, net(nl, (sw[0], FET["G"]))):
        f.append(f"{sw[0]}'s gate isn't fed from VIN with a pull-down (coil must need comma power)")
    if on(nl, cn, GND):
        f.append("K1 coil- is on GND directly")
    if on(nl, ign, VIN):
        f.append("IGN is on VIN: the coil would follow every VIN source")
    if not (on(nl, ("CR1", K), cp) and on(nl, ("CR1", A), cn)):
        f.append("CR1 flyback is not cathode coil+ / anode coil-")
    for r, a, b in resistors(nl):
        if net(nl, ign) in (a, b) and r_value(nl, r) < 47e3:
            f.append(f"{r} ({nl.comps[r]['value']}) loads +15: under 47 kohm")
    for r, p in nl.nodes(*ign):
        if r.startswith("D") and r not in series and not on(nl, (r, K), ign):
            f.append(f"{r} conducts from +15 elsewhere than the coil")
    return f


def check_in_gating(nl):
    """SPEC.md P14: U1/U2 IN follow SBU1 only with +15 on. IN reaches SBU1
    through a resistor; an NMOS (gate fed from VIN) holds IN low; a second NMOS,
    gated from +15 (through a resistor), releases it."""
    f = []
    ins = net(nl, ("U1", SW["IN"]))
    if ins != net(nl, ("U2", SW["IN"])):
        f.append("U1 and U2 IN are on different nets")
    if ins == net(nl, SBU1):
        return f + ["U1/U2 IN are on SBU1 directly: no ignition gating"]
    if not any({a, b} == {ins, net(nl, SBU1)} for _r, a, b in resistors(nl)):
        f.append("U1/U2 IN don't reach SBU1 through a resistor")
    hold = [q for q in fets(nl) if on(nl, (q, FET["D"]), ("U1", SW["IN"])) and on(nl, (q, FET["S"]), GND)]
    if not hold:
        return f + ["no NMOS holds U1/U2 IN low"]
    g = net(nl, (hold[0], FET["G"]))
    if not gate_ok(nl, g):
        f.append(f"{hold[0]}'s gate isn't fed from VIN with a pull-down")
    rel = [q for q in fets(nl) if net(nl, (q, FET["D"])) == g and on(nl, (q, FET["S"]), GND)]
    if not rel:
        f.append(f"nothing releases {hold[0]} with +15 on")
    elif not any({a, b} == {net(nl, (rel[0], FET["G"])), net(nl, IGN_15)} for _r, a, b in resistors(nl)):
        # one resistor straight from +15 (a multi-hop path could run through GND)
        f.append(f"{rel[0]}'s gate isn't driven from +15")
    return f


def check_no_bridge(nl):
    """Nothing but K1 touches the car-side bus lines (and their ESD diode): no
    copper, part or switch can join car to camera with K1 released."""
    f = []
    for side in (CAR_P, CAR_N):
        nodes = nl.nodes(*side)
        allowed = {side, ("K1", K1["COM_P"] if side == CAR_P else K1["COM_N"]), ("D3", "1" if side == CAR_P else "2")}
        if nodes - allowed:
            f.append(f"car side {side} touches {sorted(nodes - allowed)}")
        if on(nl, side, CAM_P) or on(nl, side, CAM_N):
            f.append(f"car side {side} is on a camera-side net")
    if on(nl, CAM_P, CAM_N) or on(nl, CAR_P, CAR_N):
        f.append("H and L shorted")
    if not is_mpn(nl, "D3", "PESD1CAN"):
        f.append("D3 on the car side is not a PESD1CAN")
    return f


def check_rejoin(nl):
    """K1 powered, SBU1 low: U1/U2 NC throws join the comma's car side to the
    camera; SBU1 has a DC path to GND so it idles low. (How IN follows SBU1:
    check_in_gating.)"""
    f = []
    for ref, com, nc in (("U1", CAM_P, COMMA_CAR_P), ("U2", COMMA_CAR_N, CAM_N)):
        if not is_mpn(nl, ref, "DG419"):
            f.append(f"{ref} is not a DG419")
            continue
        if not on(nl, (ref, SW["COM"]), com):
            f.append(f"{ref} COM is not on {com}")
        if not on(nl, (ref, SW["NC"]), nc):
            f.append(f"{ref} NC is not on {nc}")
    # SBU1 -> resistor chain -> GND (comma: ~100-240 ohm, OBD-C.sch.pdf)
    if not resistive_path(nl, net(nl, SBU1), net(nl, GND)):
        f.append("SBU1 has no resistor path to GND (would float, no orientation/idle-low)")
    return f


def resistors(nl):
    for ref in nl.comps:
        if ref.startswith("R"):
            yield ref, net(nl, (ref, "1")), net(nl, (ref, "2"))


def resistive_path(nl, a, b, seen=None):
    seen = seen or {a}
    for _ref, x, y in resistors(nl):
        for s, t in ((x, y), (y, x)):
            if s == a and t not in seen:
                if t == b or resistive_path(nl, t, b, seen | {t}):
                    return True
    return False


def check_termination(nl):
    """Termination only when split: no resistor sits directly across any bus
    pair, and each side's 120 ohm hangs off a switch NO throw that carries
    nothing else."""
    f = []
    bus = {net(nl, p) for p in BUS_PINS}
    for ref, x, y in resistors(nl):
        if x in bus and y in bus:
            f.append(f"{ref} sits across bus nets {x}/{y}: always-on termination")
    for sw, other in (("U1", CAM_N), ("U2", COMMA_CAR_P)):
        nodes = nl.nodes(sw, SW["NO"])
        rs = [r for r, _ in nodes if r.startswith("R")]
        if len(nodes) != 2 or len(rs) != 1:
            f.append(f"{sw} NO should carry exactly one resistor, has {sorted(nodes)}")
            continue
        r = rs[0]
        far = net(nl, (r, "2")) if on(nl, (r, "1"), (sw, SW["NO"])) else net(nl, (r, "1"))
        if far != net(nl, other):
            f.append(f"{r} (on {sw} NO) does not end on {other}")
        if nl.comps[r]["value"] != "120":
            f.append(f"{r} is {nl.comps[r]['value']}, not 120 ohm")
    return f


def check_passthrough(nl):
    """J3.n <-> J4.n: plain pins touch nothing else. That includes 13 (the
    VCU's sensor-ground output, not chassis) and 26 (+30, the VCU's own feed):
    neither may reach board GND or VIN (SPEC.md: P2/P3 withdrawn)."""
    f = []
    for pin in PLAIN:
        nodes = nl.nodes("J3", str(pin))
        if nodes != {("J3", str(pin)), ("J4", str(pin))}:
            f.append(f"pin {pin}: expected only J3.{pin}-J4.{pin}, got {sorted(nodes)}")
    for pin in (21, 22, 25):
        if not on(nl, ("J3", str(pin)), ("J4", str(pin))):
            f.append(f"pin {pin}: J3 and J4 not joined")
    return f


def check_protection(nl):
    """Over-voltage: D9 on VIN; U1/U2 supply behind R + zener (P5); Q1 gate
    zener-clamped (P4). VIN comes from J2 only: the VCU's +15 feed must not
    power the comma."""
    f = []
    if not (on(nl, ("D9", K), VIN) and on(nl, ("D9", A), GND)):
        f.append("D9 TVS is not cathode VIN / anode GND")
    for ref in ("U1", "U2"):
        for p in ("V+", "VL"):
            if on(nl, (ref, SW[p]), VIN):
                f.append(f"{ref} {p} is on raw VIN (abs max 18 V < D9 clamp)")
    vsw = net(nl, ("U1", SW["V+"]))
    zs = [r for r, p in nl.nets.get(vsw, ()) if r.startswith("D") and p == K and on(nl, (r, A), GND)]
    if not zs or not any(nl.comps[z]["fields"].get("MPN", "") == "BZT52C13" for z in zs):
        f.append("U1/U2 supply has no 13 V zener to GND (P15)")
    for q in fets(nl):
        if nl.comps[q]["fields"].get("MPN", "").startswith(("2N7002", "BSS123")):
            g = net(nl, (q, FET["G"]))
            if net(nl, VIN) in {a for _r, a, b in resistors(nl) if b == g} | {b for _r, a, b in resistors(nl) if a == g} \
                    and not gate_ok(nl, g):
                f.append(f"{q}'s gate divider lets it see more than VIN/2 (VGS max 20 V, D9 clamps at 26 V)")
    # the coil switch holds off +15 transients with J2 off: >= 100 V (review, datasheet check)
    cn = ("K1", K1["COIL_B"])
    for q in fets(nl):
        if on(nl, (q, FET["D"]), cn) and not nl.comps[q]["fields"].get("MPN", "").startswith("BSS123"):
            f.append(f"{q} switches the coil but isn't the 100 V BSS123 (positive +15 transients)")
    # the coil's series diode takes negative +15 transients: >= 200 V working
    for r, p in nl.nodes(*IGN_15):
        if r.startswith("D") and p == A and on(nl, (r, K), ("K1", K1["COIL_A"])) and \
                not nl.comps[r]["fields"].get("MPN", "").startswith("BAV21"):
            f.append(f"{r} feeds the coil from +15 but isn't the 200 V BAV21W (negative +15 transients)")
    if not any(net(nl, (r, "1")) == net(nl, VIN) and net(nl, (r, "2")) == vsw or
               net(nl, (r, "2")) == net(nl, VIN) and net(nl, (r, "1")) == vsw for r, _, _ in resistors(nl)):
        f.append("U1/U2 supply is not fed from VIN through a resistor")
    gate = net(nl, ("Q1", FET["G"]))
    if not any(r.startswith("D") and p == K and on(nl, (r, A), GND) and nl.comps[r]["fields"].get("MPN", "").startswith("BZT52C5V6")
               for r, p in nl.nets.get(gate, ())):
        f.append("Q1 gate has no 5.6 V zener to GND")
    for r, p in nl.nodes(*IGN_15):
        if r.startswith("D") and p == A and on(nl, (r, K), VIN):
            f.append(f"{r} feeds +15 into VIN (the VCU's +15 must not power the comma)")
    return f


def check_comma_link(nl):
    """J1 follows comma's OBD-C assignment; CAN3 and power reach J2 (P1)."""
    f = []
    want = [(("J1", "B2"), CAM_P), (("J1", "B3"), CAM_N), (("J1", "A11"), ("J3", "22")), (("J1", "A10"), ("J3", "21")),
            (("J1", "B11"), ("J2", "2")), (("J1", "B10"), ("J2", "1")), (("J1", "A4"), VIN), (("J1", "B9"), VIN),
            (("J1", "A1"), GND), (("J1", "S1"), GND), (("J1", "S4"), GND)]
    for a, b in want:
        if not on(nl, a, b):
            f.append(f"{a} is not on the net of {b}")
    if not (on(nl, ("Q1", FET["S"]), GND) and any({a, b} == {net(nl, SBU2), net(nl, ("Q1", FET["D"]))} for _r, a, b in resistors(nl))):
        f.append("SBU2 is not pulled to GND through 1 k by Q1")
    if not any({a, b} == {net(nl, IGN_15), net(nl, ("Q1", FET["G"]))} for _r, a, b in resistors(nl)):
        f.append("Q1's gate isn't fed from +15 through a resistor")
    for pins, what in ((("A4", "A9", "B4", "B9"), VIN), (("A1", "A12", "B1", "B12", "S1", "S2", "S3", "S4"), GND)):
        for p in pins:
            if not on(nl, ("J1", p), what):
                f.append(f"J1.{p} is not on the net of {what}")
    for d, h, l in (("D1", ("J1", "B11"), ("J1", "B10")), ("D2", CAM_P, CAM_N), ("D3", CAR_P, CAR_N), ("D8", ("J3", "22"), ("J3", "21"))):
        if not (on(nl, (d, "1"), h) and on(nl, (d, "2"), l) and on(nl, (d, "3"), GND)):
            f.append(f"{d} doesn't protect {h}/{l} (pin 1 H, 2 L, 3 GND)")
    return f


CHECKS = [check_bypass, check_coil_supply, check_in_gating, check_no_bridge, check_rejoin, check_termination, check_passthrough, check_protection, check_comma_link]


def run(nl):
    return {c.__name__: c(nl) for c in CHECKS}


def main(path):
    bad = 0
    for name, fails in run(Netlist.load(path)).items():
        print(("FAIL " if fails else "ok   ") + name)
        for m in fails:
            print("     " + m)
        bad += bool(fails)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
