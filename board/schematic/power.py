"""Power in, and ignition to SBU2 (SPEC.md "Power", "Ignition to SBU2").

VIN is J2.4 (comma power) OR'd with harness 12 V and IGN through Schottkys
(SPEC.md P3, as comma's harness box), clamped by D9. VIN feeds the U1/U2
supply (through R1/D6) and the comma's USB-C VBUS; K1's coil is on IGN
(switching.py, SPEC.md P11).
"""

from parts import part


def build(n):
    j2 = part("MOLEX4", "J2")  # comma power pinout (Harness_Box.pdf J2)
    j2[1] += n.COMMA_N  # CAN3_L
    j2[2] += n.COMMA_P  # CAN3_H
    j2[3] += n.GND
    j2[4] += n.VIN

    tvs = part("TVS", "D9")  # pin 1 = cathode
    tvs[1] += n.VIN
    tvs[2] += n.GND

    for ref, src in (("D4", n.Harness_12v), ("D5", n.IGN)):
        d = part("D_SS210", ref)
        d["K"] += n.VIN
        d["A"] += src

    # IGN high -> Q1 on -> SBU2 to GND through R7 1 k ("ignition pulls signal low")
    r = part("R_1k", "R6")
    r[1] += n.IGN
    r[2] += n.Q1_G
    r = part("R_1k", "R8")
    r[1] += n.Q1_G
    r[2] += n.GND
    z = part("Z_5V6", "D7")  # SPEC.md P4: IGN/2 reaches VGS max at 16 V
    z["K"] += n.Q1_G
    z["A"] += n.GND
    q = part("NMOS", "Q1")
    q["G"] += n.Q1_G
    q["S"] += n.GND
    q["D"] += n.Q1_D
    r = part("R_1k", "R7")
    r[1] += n.SBU2
    r[2] += n.Q1_D
