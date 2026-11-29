"""J1 USB-C to the comma, J3 (VCU side) and J4 (car harness side), their ESD
diodes (SPEC.md "Connectors").

J3 / J4 carry the Volvo VCU1 connector 4/338.EB (SPEC.md "J3 / J4"): J3 to the
VCU through the pigtail, J4 to the car's harness plug. J3.n joins J4.n in
copper for every used pin except 19/20 (Mid 1 CAN), which go through K1 /
U1-U2 (switching.py). Pin 13 is the VCU's sensor-ground output and pin 26 its
+30 feed: copper only, never board GND or VIN (SPEC.md P2/P3 withdrawn).
"""

from skidl import Net, Pin

from nets import nc
from parts import part

# J3 <-> J4 copper only (upstream's unnamed nets)
PLAIN = [2, 4, 11, 12, 13, 23, 24, 26, 27, 28, 29, 30, 31, 32]
UNUSED = [1, 3, 5, 6, 7, 8, 9, 10, 14, 15, 16, 17, 18]


def build(n):
    j3 = part("HARNESS32", "J3")  # VCU side, through the pigtail
    j4 = part("HARNESS32", "J4")  # car harness plug
    for pin in PLAIN:
        Net(f"PASS_{pin}") & j3[pin] & j4[pin]
    for pin in UNUSED:
        nc(j3[pin], "not connected upstream, either side")
        nc(j4[pin], "not connected upstream, either side")
    for pin, net in ((21, n.RADAR_N), (22, n.RADAR_P), (25, n.IGN)):
        j3[pin] += net
        j4[pin] += net
    j3[19] += n.VCU_N
    j3[20] += n.VCU_P
    j4[19] += n.CAMERA_N
    j4[20] += n.CAMERA_P

    # USB-C, comma's OBD-C assignment (hardware/harness/OBD-C.sch.pdf)
    j1 = part("USB_C", "J1")
    j1.add_pins(*(Pin(num=s, name="SHIELD", func=Pin.types.PASSIVE) for s in ("S2", "S3", "S4")))
    for pin in ("A1", "A12", "B1", "B12", "S1", "S2", "S3", "S4"):  # S2-S4: SPEC.md P8
        j1[pin] += n.GND
    for pin in ("A4", "A9", "B4", "B9"):
        j1[pin] += n.VIN
    j1["A2"] += n.VCU_P_C   # CAN0_H (car)
    j1["A3"] += n.VCU_N_C   # CAN0_L
    j1["B2"] += n.CAMERA_P  # CAN2_H (camera)
    j1["B3"] += n.CAMERA_N  # CAN2_L
    j1["A11"] += n.RADAR_P  # CAN1_H
    j1["A10"] += n.RADAR_N  # CAN1_L
    j1["B11"] += n.COMMA_P  # CAN3_H (comma power, J2.2)
    j1["B10"] += n.COMMA_N  # CAN3_L (J2.1)
    j1["A8"] += n.SBU1
    j1["B8"] += n.SBU2
    for pin in ("A5", "A6", "A7", "B5", "B6", "B7"):
        nc(j1[pin], "CC/USB2 lines, unused on comma's harness (OBD-C.sch.pdf)")

    # one PESD1CAN per pair: pin 1 = H, pin 2 = L, 3 = GND (upstream)
    for ref, h, l in (("D1", n.COMMA_P, n.COMMA_N), ("D2", n.CAMERA_P, n.CAMERA_N),
                      ("D3", n.VCU_P, n.VCU_N), ("D8", n.RADAR_P, n.RADAR_N)):
        d = part("ESD_CAN", ref)
        d[1] += h
        d[2] += l
        d[3] += n.GND
