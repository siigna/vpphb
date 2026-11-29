"""Bypass relay K1 and split switches U1/U2 (SPEC.md "Blocks").

K1's coil runs from IGN (SPEC.md P11), so K1 is released, and the bus is
copper, whenever the ignition is off or the box is unplugged.
K1 unpowered: NC joins VCU <-> CAMERA in copper (Omron G5V-2, K046-E1-06 p4:
COM 13/4, NC 11/6, NO 9/8, coil 1-16). K1 powered: the VCU lines go to the
comma (J1 A2/A3) and to U1/U2. SBU1 low: U1/U2 NC rejoin the bus. SBU1 high
(the comma intercepting): split, each side terminated by 120 ohm through the
switches' NO throws (R4 camera side, R5 the comma's car side, SPEC.md P7).
"""

from skidl import Pin

from parts import part


def build(n):
    k = part("RELAY", "K1")
    cr = part("D_1N4148W", "CR1")  # flyback: pin 1 = cathode
    for pin in (*k.pins, *cr.pins):  # upstream's symbols type these UNSPECIFIED; contacts, coil, diode are passive
        pin.func = Pin.types.PASSIVE
    k[13] += n.VCU_P      # pole 1 COM
    k[11] += n.CAMERA_P   # pole 1 NC
    k[9] += n.VCU_P_C     # pole 1 NO
    k[4] += n.VCU_N       # pole 2 COM
    k[6] += n.CAMERA_N    # pole 2 NC
    k[8] += n.VCU_N_C     # pole 2 NO
    k[16] += n.IGN        # coil (no polarity) from IGN only, SPEC.md P11: ignition off = copper
    k[1] += n.GND
    cr[1] += n.IGN
    cr[2] += n.GND

    # DG419LE pin table (Vishay 76432 p1): 1 COM(D) 2 NC(S1) 3 GND 4 V+ 5 VL 6 IN 7 V- 8 NO(S2)
    u1 = part("SW", "U1")
    u1["COM"] += n.CAMERA_P
    u1["NC"] += n.VCU_P_C
    u1["NO"] += n.U1_NO
    u2 = part("SW", "U2")
    u2["COM"] += n.VCU_N_C
    u2["NC"] += n.CAMERA_N
    u2["NO"] += n.U2_NO
    for u, c in ((u1, "C1"), (u2, "C2")):
        u["IN"] += n.SBU1
        u["V+"] += n.VSW
        u["VL"] += n.VSW
        u["V-"] += n.GND
        u["GND"] += n.GND
        cap = part("C_100n_50V", c)  # SPEC.md P6, at the IC
        cap[1] += n.VSW
        cap[2] += n.GND

    # split terminations
    r = part("R_120", "R4")
    r[1] += n.U1_NO
    r[2] += n.CAMERA_N
    r = part("R_120", "R5")
    r[1] += n.U2_NO
    r[2] += n.VCU_P_C

    # SBU1 load: 240 ohm to GND, comma's value (Harness_Box.pdf R2/R3)
    r = part("R_120", "R2")
    r[1] += n.SBU1
    r[2] += n.SBU1_MID
    r = part("R_120", "R3")
    r[1] += n.SBU1_MID
    r[2] += n.GND

    # U1/U2 supply clamp (SPEC.md P5): D9 clamps VIN up to 26 V, DG419LE abs max 18 V.
    # Static I+ + IL <= 10 uA (76432 p3), so 1 k drops < 0.1 V
    r = part("R_1k", "R1")
    r[1] += n.VIN
    r[2] += n.VSW
    z = part("Z_16V", "D6")
    z["K"] += n.VSW
    z["A"] += n.GND
