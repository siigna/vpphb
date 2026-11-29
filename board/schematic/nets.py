"""Board-wide nets, named as upstream's schematic (SPEC.md), and the no-connect log."""

import builtins
from types import SimpleNamespace

from skidl import POWER, Net

NO_CONNECTS = []  # (ref, pin number, reason)


def nc(pin, reason):
    """Mark a pin unconnected on purpose; every one carries its reason."""
    assert reason, "a no-connect needs a reason"
    pin += builtins.NC  # SKiDL installs NC as a builtin
    NO_CONNECTS.append((pin.part.ref, pin.num, reason))


def make():
    n = SimpleNamespace()
    names = [
        "GND", "VIN", "VSW", "IGN", "Harness_12v",
        # camera bus: car (VCU) side, camera side, and the comma's car side
        "VCU_P", "VCU_N", "CAMERA_P", "CAMERA_N", "VCU_P_C", "VCU_N_C",
        "RADAR_P", "RADAR_N", "COMMA_P", "COMMA_N",
        "SBU1", "SBU2", "SBU1_MID", "Q1_G", "Q1_D", "U1_NO", "U2_NO",
    ]
    for name in names:
        setattr(n, name, Net(name))
    # fed from outside the board (harness, J2) or through the OR diodes / R1
    for net in (n.GND, n.VIN, n.VSW, n.IGN, n.Harness_12v):
        net.drive = POWER
    return n
