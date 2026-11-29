"""Fixed routes, laid before freerouting (and then protected like upstream's).

ROUTES: (net, layer, width mm, [(x, y), ...]); VIAS: (net, (x, y)), upstream's
0.6/0.3 via. Board coordinates, mm. Each one says why it isn't left to
freerouting (which failed these every try, 2026-11-28).
"""

ROUTES = [
    # K1 coil+ (16) to CR1's cathode: upstream's segment between them, dropped by
    # renet because both pads changed net (VIN -> COIL_P, SPEC.md P11/P12); same place
    ("COIL_P", "F.Cu", 0.5, [(156.49, 74.97), (159.766, 74.983)]),
    # COMMA_P (CAN3_H) from its F.Cu stub at D1.1 down to In2, then to J2.2 (SPEC.md P1).
    # Via 0.51 mm from RADAR_P, 0.36 mm from D1.1; In2 leg 0.9 mm from the GND via
    # at (141.478, 104.14) and 1.5 mm above COMMA_N's In2 run
    # R1 (VIN -> VSW, SPEC.md P5) straight down into D9's VIN pad (top edge 98.2)
    ("VIN", "F.Cu", 0.5, [(147.325, 96.5), (147.325, 98.6)]),
    # VSW (SPEC.md P5): R1.2 down a via, up In2 to upstream's 1 mm V+/VL bridge
    # (kept by renet as VSW). The path freerouting found on In1 (the GND plane),
    # moved to In2. Clears the VCU_P_C and GND vias by >= 1.17 mm, CAMERA_N by 0.52
    ("VSW", "F.Cu", 0.25, [(145.675, 96.5), (145.675, 94.922)]),
    ("VSW", "In2.Cu", 0.3, [(145.675, 94.922), (145.675, 84.588), (140.462, 79.375)]),
    # C2.1 (U2 decoupling, VSW) straight down onto upstream's 1 mm VSW bridge (y 86.995)
    ("VSW", "F.Cu", 0.4, [(135.475, 85.0), (135.475, 86.995)]),
    # C1.2 (U1 decoupling GND) to its return via: the pad sits inside a ring of
    # VSW copper (C1.1 -> D6 -> U1.4 -> the U1 bridge), so the pour can't reach in
    # and build.via_spot finds nothing. Via 0.6 mm from U1.4, 0.65 from x 143.48
    ("GND", "F.Cu", 0.4, [(141.475, 77.6), (142.5, 78.2)]),
    ("COMMA_P", "F.Cu", 0.2, [(139.954, 104.648), (139.954, 103.75)]),
    ("COMMA_P", "In2.Cu", 0.25, [(139.954, 103.75), (141.2, 105.2), (146.4, 106.0)]),
]

VIAS = [
    ("GND", (142.5, 78.2)),
    ("COMMA_P", (139.954, 103.75)),
    ("VSW", (145.675, 94.922)),
    ("VSW", (140.462, 79.375)),
]

# Pads link.py routes over In2 (before freerouting), in order: freerouting
# failed each of these every try on 2026-11-29 (the board is crowded round
# the review-round-1 parts; In2 is nearly empty).
LINKS = [
    ("D10", "1"),   # COIL_P -> K1.16
    ("CR1", "2"),   # COIL_N -> K1.1
    ("Q2", "3"),    # COIL_N
    ("R9", "1"),    # VIN -> J2.4
    ("R12", "1"),   # VIN
    ("R5", "2"),    # VCU_P_C -> K1.9
    ("R2", "1"),    # SBU1 -> its vias
    ("R11", "1"),   # SBU1
]

# Wide In2 paths in parallel with upstream's copper (review round 2): the VCU's
# +30 feed (pin 26) passes through on upstream's 0.2 mm F.Cu track (about 0.7 A
# at a 10 C rise) and the VCU's draw there is unknown. (from, to, width mm)
THT_LINKS = [
    (("J3", "26"), ("J4", "26"), 1.0),
]
