"""Power in, and ignition to SBU2 (SPEC.md "Power", "Ignition to SBU2").

VIN is J2.4 only (comma power from the OBD port, which also brings the box's
only ground), clamped by D9. The VCU connector's +30 (26) and +15 (25) are
the VCU's own 0.35 mm2 fused feeds: they don't power the comma (P3 withdrawn). VIN feeds the U1/U2
supply (through R1/D6) and the comma's USB-C VBUS; K1's coil is on IGN,
gated by VIN (switching.py, SPEC.md P11/P12).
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

    # IGN high -> Q1 on -> SBU2 to GND through R7 1 k ("ignition pulls signal low")
    # 47k/47k (SPEC.md P13): 0.13 mA from +15, not 6 mA (DMN3200U VGS(th) <= 1.0 V)
    r = part("R_47k", "R6")
    r[1] += n.IGN
    r[2] += n.Q1_G
    r = part("R_47k", "R8")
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
