"""Bypass relay K1 and split switches U1/U2 (SPEC.md "Blocks").

K1's coil runs from IGN through D10 and returns through Q2, which only conducts
with comma power on VIN (SPEC.md P11, P12). So K1 is released, and the bus is
copper, whenever the ignition is off, comma power is off, or the box is unplugged.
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
    cr = part("D_1N4148W", "CR1")  # flyback, across the coil only: pin 1 = cathode
    d10 = part("D_BAV21W", "D10")  # series, +15 -> coil (SPEC.md P12): 200 V reverse
    for pin in (*k.pins, *cr.pins, *d10.pins):  # upstream's symbols type these UNSPECIFIED; contacts, coil, diodes are passive
        pin.func = Pin.types.PASSIVE
    k[13] += n.VCU_P      # pole 1 COM
    k[11] += n.CAMERA_P   # pole 1 NC
    k[9] += n.VCU_P_C     # pole 1 NO
    k[4] += n.VCU_N       # pole 2 COM
    k[6] += n.CAMERA_N    # pole 2 NC
    k[8] += n.VCU_N_C     # pole 2 NO
    # coil (no polarity): +15 through D10, low side through Q2, which is on only
    # with comma power (VIN). With J2 off, the coil's current can't reach the
    # box's floating GND (only R6/R8's <= 0.17 mA at 16 V does); a negative +15 is
    # blocked by D10, and a shorted CR1 loads +15 only with J2 on (a double fault).
    d10[2] += n.IGN       # anode
    d10[1] += n.COIL_P    # cathode
    k[16] += n.COIL_P
    k[1] += n.COIL_N
    cr[1] += n.COIL_P
    cr[2] += n.COIL_N
    q2 = part("NMOS_BSS123", "Q2")  # 100 V: holds off +15 transients with J2 off
    q2["D"] += n.COIL_N
    q2["S"] += n.GND
    q2["G"] += n.Q2_G
    r = part("R_47k", "R9")   # VIN/2 to the gate: 6 V at 12 V, 13 V at D9's 26 V clamp (VGS max 20)
    r[1] += n.VIN
    r[2] += n.Q2_G
    r = part("R_47k", "R10")  # gate pull-down: no VIN (J2 off) -> coil off
    r[1] += n.Q2_G
    r[2] += n.GND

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
        u["IN"] += n.SW_IN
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

    # switch input gating (SPEC.md P14): IN follows SBU1 only with +15 on.
    # Ignition off -> Q4 off -> Q3 on -> IN low -> NC throws: no termination,
    # whatever the comma does with SBU1. SBU1's own 240 ohm load is untouched.
    r = part("R_10k", "R11")
    r[1] += n.SBU1
    r[2] += n.SW_IN
    q3 = part("NMOS_2N7002", "Q3")
    q3["D"] += n.SW_IN
    q3["S"] += n.GND
    q3["G"] += n.Q3_G
    r = part("R_47k", "R12")  # VIN/2 holds Q3 on
    r[1] += n.VIN
    r[2] += n.Q3_G
    r = part("R_47k", "R13")
    r[1] += n.Q3_G
    r[2] += n.GND
    q4 = part("NMOS_2N7002", "Q4")  # +15 on: Q4 pulls Q3's gate down
    q4["D"] += n.Q3_G
    q4["S"] += n.GND
    q4["G"] += n.Q1_G        # IGN/2, clamped by D7 (power.py)

    # U1/U2 supply clamp (SPEC.md P5): D9 clamps VIN up to 26 V, DG419LE abs max 18 V.
    # Static I+ + IL <= 10 uA (76432 p3), so 1 k drops < 0.1 V
    r = part("R_1k", "R1")
    r[1] += n.VIN
    r[2] += n.VSW
    z = part("Z_13V", "D6")
    z["K"] += n.VSW
    z["A"] += n.GND
