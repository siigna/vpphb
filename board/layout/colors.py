# Adapted from leaf-gw hardware/board/layout/colors.py
# (MIT, Copyright (c) 2026 Stephen Bouche; see ATTRIBUTION.md).
"""Write copies of the board with each JLCPCB solder-mask / silkscreen /
finish choice in its stackup, for render.sh's colour previews (the order picks
the colour; the board file carries none), with stand-in 3D models swapped in
for upstream's, which aren't in the repo (`${KICAD_USER_3D_MODELS}`).

    kicad-python colors.py board.kicad_pcb out_dir   # prints the scheme names
"""

import os
import re
import sys

# name: (mask, silkscreen, finish); JLCPCB's mask colours
SCHEMES = {
    "green-hasl": ("Green", "White", "HAL lead-free"),
    "green-enig": ("Green", "White", "ENIG"),
    "black-enig": ("Black", "White", "ENIG"),
    "white-enig": ("White", "Black", "ENIG"),
    "blue-enig": ("Blue", "White", "ENIG"),
    "purple-enig": ("Purple", "White", "ENIG"),
    "red-enig": ("Red", "White", "ENIG"),
    "yellow-enig": ("Yellow", "Black", "ENIG"),
}

# upstream's model file -> (KiCad stock model, offset xyz mm, rotate xyz deg),
# for renders only (the board keeps upstream's names). The custom footprints
# whose origin is the body centre and whose pads match KiCad's package
# (checked for the CPL) take the stock model as is. The relay's origin is
# off pin 1: its pin 1 sits at (-8.85, 3.535) with pin 1 -> 4 along +x,
# where KiCad's footprint has pin 1 at the origin and pin 1 -> 4 along +y.
STAND_INS = {
    "DMN3200U-7.stp": ("Package_TO_SOT_SMD.3dshapes/SOT-23.stpZ", (0, 0, 0), (0, 0, 0)),
    "PESD1CAN.stp": ("Package_TO_SOT_SMD.3dshapes/SOT-23.stpZ", (0, 0, 0), (0, 0, 0)),
    "Vishay DG419LEDY-T1-GE4.STEP": ("Package_SO.3dshapes/SOIC-8_3.9x4.9mm_P1.27mm.stpZ", (0, 0, 0), (0, 0, 0)),
    "SMAJ36CA.stp": ("Diode_SMD.3dshapes/D_SMA.stpZ", (0, 0, 0), (0, 0, 0)),
    "SOD123_DIO.step": ("Diode_SMD.3dshapes/D_SOD-123.stpZ", (0, 0, 0), (0, 0, 0)),
    "Omron G5V-2.stp": ("Relay_THT.3dshapes/Relay_DPDT_Omron_G5V-2.stpZ", (-8.85, -3.535, 0), (0, 0, -90)),  # KiCad turns z clockwise
}
# Molex's own STEP for J2 (TraceParts, not redistributable here), used if it's
# there. Placement from the STEP itself: its tails stand at x +-1.5, y 3.95 and
# 6.95 (z up) and its locating peg at (0, -0.4), so offset (-1.5, -3.95) puts
# the tails on the footprint's 2 x 2 pads and the peg 0.06 mm from its hole.
# (Upstream's block, offset (-1.5, 0) rotated -90 about x, was for another copy.)
J2_STEP = os.path.expanduser("~/src/datasheets/volvo-harness-box/molex_2125280400.stp")
J2_PLACE = ((-1.5, -3.95, 0), (0, 0, 0))


def model_block(path, off, rot):
    x, y, z = off
    a, b, c = rot
    return (f'(model "{path}"\n\t\t\t(offset\n\t\t\t\t(xyz {x} {y} {z})\n\t\t\t)\n\t\t\t(scale\n\t\t\t\t(xyz 1 1 1)\n\t\t\t)'
            f'\n\t\t\t(rotate\n\t\t\t\t(xyz {a} {b} {c})\n\t\t\t)\n\t\t)')


def stand_ins(text):
    for name, (stock, off, rot) in STAND_INS.items():
        pat = re.compile(r'\(model "\$\{KICAD_USER_3D_MODELS\}/' + re.escape(name) + r'".*?\n\t\t\)', re.S)
        text = pat.sub(model_block("${KICAD10_3DMODEL_DIR}/" + stock, off, rot), text)
    if os.path.exists(J2_STEP):
        pat = re.compile(r'\(model "\$\{KICAD_USER_3D_MODELS\}/Molex 2125280400\.STEP".*?\n\t\t\)', re.S)
        text = pat.sub(model_block(J2_STEP, *J2_PLACE), text)
    return text


def colour(text, mask, silk, finish):
    """Set the existing stackup's mask and silk colours and its copper finish."""
    for layer, c in (("F.Mask", mask), ("B.Mask", mask), ("F.SilkS", silk), ("B.SilkS", silk)):
        pat = re.compile(r'(\(layer "' + re.escape(layer) + r'"\s*\(type "[^"]*"\))(\s*\(color "[^"]*"\))?')
        text, n = pat.subn(lambda m: m.group(1) + f'\n\t\t\t\t(color "{c}")', text, count=1)
        assert n == 1, f"no {layer} in the stackup"
    text, n = re.subn(r'\(copper_finish "[^"]*"\)', f'(copper_finish "{finish}")', text, count=1)
    if not n:
        text = text.replace("(dielectric_constraints", f'(copper_finish "{finish}")\n\t\t\t(dielectric_constraints', 1)
    return text


if __name__ == "__main__":
    src, out = sys.argv[1], sys.argv[2]
    text = stand_ins(open(src).read())
    assert "(stackup" in text, "expected the board's own stackup"
    os.makedirs(out, exist_ok=True)
    for name, scheme in SCHEMES.items():
        with open(os.path.join(out, f"{name}.kicad_pcb"), "w") as fh:
            fh.write(colour(text, *scheme))
        print(name)
