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


def check_coil_supply(nl):
    """K1's coil runs from IGN only (SPEC.md P11): ignition off, or no IGN,
    releases K1 whatever powers VIN. CR1 is the coil's flyback."""
    f = []
    ign = ("J3", "25")
    if not (on(nl, ("K1", K1["COIL_A"]), ign) and on(nl, ("K1", K1["COIL_B"]), GND)):
        f.append("K1 coil is not across IGN/GND")
    if on(nl, ign, VIN):
        f.append("IGN is on VIN: the coil would follow every VIN source")
    if not (on(nl, ("CR1", K), ("K1", K1["COIL_A"])) and on(nl, ("CR1", A), ("K1", K1["COIL_B"]))):
        f.append("CR1 flyback is not cathode coil+ / anode coil-")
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
    camera; SBU1 has a DC path to GND so it idles low."""
    f = []
    for ref, com, nc in (("U1", CAM_P, COMMA_CAR_P), ("U2", COMMA_CAR_N, CAM_N)):
        if not is_mpn(nl, ref, "DG419"):
            f.append(f"{ref} is not a DG419")
            continue
        if not on(nl, (ref, SW["COM"]), com):
            f.append(f"{ref} COM is not on {com}")
        if not on(nl, (ref, SW["NC"]), nc):
            f.append(f"{ref} NC is not on {nc}")
        if not on(nl, (ref, SW["IN"]), SBU1):
            f.append(f"{ref} IN is not on SBU1")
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
    if not zs or not any(nl.comps[z]["fields"].get("MPN", "").startswith("BZT52C16") for z in zs):
        f.append("U1/U2 supply has no 16 V zener to GND")
    if not any(net(nl, (r, "1")) == net(nl, VIN) and net(nl, (r, "2")) == vsw or
               net(nl, (r, "2")) == net(nl, VIN) and net(nl, (r, "1")) == vsw for r, _, _ in resistors(nl)):
        f.append("U1/U2 supply is not fed from VIN through a resistor")
    gate = net(nl, ("Q1", FET["G"]))
    if not any(r.startswith("D") and p == K and on(nl, (r, A), GND) and nl.comps[r]["fields"].get("MPN", "").startswith("BZT52C5V6")
               for r, p in nl.nets.get(gate, ())):
        f.append("Q1 gate has no 5.6 V zener to GND")
    ign_loads = {r for r, _ in nl.nodes(*IGN_15)} - {"J3", "J4"}
    if any(r.startswith("D") and not r == "CR1" and not on(nl, (r, K), IGN_15) for r in ign_loads):
        f.append(f"a diode feeds from IGN: {sorted(ign_loads)} (the VCU's +15 must not power VIN)")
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
    if not (on(nl, ("Q1", FET["S"]), GND) and resistive_path(nl, net(nl, SBU2), net(nl, ("Q1", FET["D"])))):
        f.append("SBU2 is not pulled to GND through 1 k by Q1")
    return f


CHECKS = [check_bypass, check_coil_supply, check_no_bridge, check_rejoin, check_termination, check_passthrough, check_protection, check_comma_link]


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
