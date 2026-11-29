"""Load a footprint by library nickname: the project libraries in `PCB Files/`,
else KiCad's own (KICAD9_FOOTPRINT_DIR, set by the Nix shell)."""

import os

import pcbnew as K

HERE = os.path.dirname(os.path.abspath(__file__))
PCB_FILES = os.path.normpath(os.path.join(HERE, "..", "..", "PCB Files"))
PROJECT = {"My_Components", "Footprints"}


def lib_path(nick):
    if nick == "harness_box":
        return os.path.join(HERE, "..", "footprints", "harness_box.pretty")
    if nick in PROJECT:
        return os.path.join(PCB_FILES, nick + ".pretty")
    return os.path.join(os.environ["KICAD9_FOOTPRINT_DIR"], nick + ".pretty")


def load_footprint(nick, name):
    fp = K.FootprintLoad(lib_path(nick), name)
    if fp is None:
        raise SystemExit(f"footprint {nick}:{name} not found")
    fp.SetFPID(K.LIB_ID(nick, name))
    return fp
