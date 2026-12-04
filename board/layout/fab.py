# Adapted from leaf-gw hardware/board/layout/fab.py
# (MIT, Copyright (c) 2026 Stephen Bouche; see ATTRIBUTION.md).
"""JLCPCB fab outputs from the routed board, deterministically.

    kicad-python fab.py [OUT_DIR]       # default ../out/fab

Writes:
  gerbers/   Gerber (Protel extensions, X2 off) for the 4 copper layers, masks,
             paste, silkscreen, outline; Excellon drill (mm, PTH and NPTH apart)
  harness_box-gerbers.zip    the gerbers/ directory, ready to upload
  harness_box-bom.csv        Comment, Designator, Footprint, LCSC  (JLC BOM)
  harness_box-cpl.csv        Designator, Mid X, Mid Y, Layer, Rotation  (JLC CPL)
  harness_box-cpl-corrections.csv   what was added to each part, and why

LCSC numbers and MPNs come from the generated netlist (board/out), not the
board. Creation dates in Gerber/drill files are pinned, so the same board gives
byte-identical files.

CPL rotations: JLC places by the EasyEDA footprint of the LCSC part, whose zero
orientation is not always KiCad's. The custom footprints here (upstream's
My_Components) were checked to share KiCad's standard zero orientation (pad 1
position and pad layout, 2026-11-28), so the standard package rules apply.
Parts marked "verify" have no part-specific evidence: check them, and every
polarized part, in JLC's placement preview before paying.
"""

import csv
import io
import math
import os
import re
import shutil
import subprocess
import sys
import zipfile

import pcbnew as K

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "checks"))
from netlist import Netlist  # noqa: E402

PCB = os.path.join(HERE, "harness_box.kicad_pcb")
NET = os.path.join(HERE, "..", "out", "harness_box.net")
OUT = os.path.join(HERE, "..", "out", "fab")
NAME = "harness_box"

# footprint name regex -> (degrees CCW added to KiCad's rotation, offset, source).
# offset "centroid": the CPL point is the plated pads' bounding-box centre (JLC's
# package origin), for footprints whose KiCad origin is a pin, not the body.
# NPTH pegs are left out: with them, JLC's viewer drew J3/J4 2.9 mm and J2
# 2.1 mm toward the board edge (2026-12-03 placement preview).
CORRECTIONS = [
    (r"DG419LEDY", 270, (0, 0),
     "SOIC-8, KiCad's standard zero orientation: matthewlai/JLCKicadTools cpl_rotations_db '^SOIC-' 270; verify"),
    (r"^(DMN3200U-7|PESD1CAN|SOT-23)$", 180, (0, 0),
     "SOT-23, KiCad's standard zero orientation: kicad-jlcpcb-tools truth.csv SOT-23 0 -> 180; verify"),
    (r"^(SMAJ16A|SOD123_DIO|D_SOD-123)$", 0, (0, 0),
     "two-pad diode, pad 1 = cathode at -x as KiCad's D_SMA / D_SOD-123; verify the cathode band in the preview"),
    (r"^(Rohm ESR03|C_0603|R_0603)", 0, (0, 0), "0603 two-terminal, unpolarized"),
    (r"^Omron G5V-2", 0, "centroid", "THT relay, origin at pin 16: offset to the pad centroid; verify (pin 1 mark)"),
    (r"^(JAE |Molex )", 0, "centroid", "connector, origin at a pin: offset to the pad centroid; verify"),
]

LAYERS = ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu", "F.Mask", "B.Mask", "F.Paste", "B.Paste",
          "F.SilkS", "B.SilkS", "Edge.Cuts"]
DATE_LINES = [
    (re.compile(r"^%TF\.CreationDate,.*\*%$", re.M), "%TF.CreationDate,2026-01-01T00:00:00+00:00*%"),
    (re.compile(r"^G04 Created by KiCad.*date.*$", re.M), "G04 Created by KiCad (harness_box fab.py)*"),
    (re.compile(r"^; DRILL file .*$", re.M), "; DRILL file (harness_box fab.py)"),
    (re.compile(r"^;\s*#@! TF\.CreationDate,.*$", re.M), ";#@! TF.CreationDate,2026-01-01T00:00:00+00:00"),
    (re.compile(r"^G04 #@! TF\.CreationDate,.*$", re.M), "G04 #@! TF.CreationDate,2026-01-01T00:00:00+00:00*"),
]


def correction(fp_name):
    for pat, rot, off, src in CORRECTIONS:
        if re.search(pat, fp_name):
            return rot % 360, off, src
    raise AssertionError(f"no CPL rule for footprint {fp_name}")


def pin_dates(path):
    with open(path, encoding="latin-1") as fh:
        t = fh.read()
    for rx, rep in DATE_LINES:
        t = rx.sub(rep, t)
    with open(path, "w", encoding="latin-1") as fh:
        fh.write(t)


def gerbers(pcb, outdir):
    g = os.path.join(outdir, "gerbers")
    shutil.rmtree(g, ignore_errors=True)
    os.makedirs(g)
    subprocess.run(["kicad-cli", "pcb", "export", "gerbers", "--no-x2", "--subtract-soldermask",
                    "-l", ",".join(LAYERS), "-o", g + "/", pcb], check=True, capture_output=True)
    subprocess.run(["kicad-cli", "pcb", "export", "drill", "--format", "excellon", "--excellon-units", "mm",
                    "--excellon-zeros-format", "decimal", "--excellon-oval-format", "alternate",
                    "--excellon-separate-th", "--drill-origin", "absolute", "-o", g + "/", pcb],
                   check=True, capture_output=True)
    for f in sorted(os.listdir(g)):
        if f.endswith(".gbrjob"):
            os.remove(os.path.join(g, f))   # job file: JSON with a date and tool version, JLC doesn't use it
            continue
        pin_dates(os.path.join(g, f))
    z = os.path.join(outdir, f"{NAME}-gerbers.zip")
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(os.listdir(g)):
            zi = zipfile.ZipInfo(f, date_time=(2026, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            with open(os.path.join(g, f), "rb") as fh:
                zf.writestr(zi, fh.read())
    return sorted(os.listdir(g))


def natural(ref):
    m = re.match(r"([A-Z]+)(\d+)", ref)
    return (m.group(1), int(m.group(2)))


def assembled(b, nl):
    """(footprint, netlist component) for every board part the netlist has."""
    return [(fp, nl.comps[fp.GetReference()]) for fp in b.GetFootprints() if fp.GetReference() in nl.comps]


def bom_rows(b, nl):
    groups = {}
    for fp, c in assembled(b, nl):
        key = (c["fields"]["MPN"], str(fp.GetFPID().GetLibItemName()), c["fields"]["LCSC"])
        groups.setdefault(key, []).append(fp.GetReference())
    rows = [(m, ",".join(sorted(refs, key=natural)), f, l) for (m, f, l), refs in groups.items()]
    return sorted(rows, key=lambda r: natural(r[1].split(",")[0]))


def offset(fp, off):
    """Offset (dx, dy) mm in the footprint frame, from KiCad's origin."""
    if off != "centroid":
        return off
    # pad box in the footprint's own frame: unrotate each pad about the origin
    o, t = fp.GetPosition(), math.radians(fp.GetOrientationDegrees())
    xs, ys = [], []
    for p in fp.Pads():
        if p.GetAttribute() == K.PAD_ATTRIB_NPTH:
            continue
        q = p.GetPosition()
        x, y = K.ToMM(q.x - o.x), K.ToMM(q.y - o.y)
        xs.append(x * math.cos(t) - y * math.sin(t))
        ys.append(x * math.sin(t) + y * math.cos(t))
    return (round((min(xs) + max(xs)) / 2, 4), round((min(ys) + max(ys)) / 2, 4))


def cpl_rows(b, nl):
    rows = []
    for fp, _c in assembled(b, nl):
        rot, off, _ = correction(str(fp.GetFPID().GetLibItemName()))
        dx, dy = offset(fp, off)
        x, y = K.ToMM(fp.GetPosition().x), K.ToMM(fp.GetPosition().y)
        a = fp.GetOrientationDegrees()
        t = math.radians(a)
        # footprint frame (y down, KiCad turns CCW on screen) -> board frame
        ox = dx * math.cos(t) + dy * math.sin(t)
        oy = -dx * math.sin(t) + dy * math.cos(t)
        # the Gerbers' frame: KiCad's absolute coordinates, Y up
        rows.append((fp.GetReference(), f"{x + ox:.4f}mm", f"{-(y + oy):.4f}mm", "Top", f"{(a + rot) % 360:.1f}"))
    return sorted(rows, key=lambda r: natural(r[0]))


def corrections_table(b, nl):
    out = []
    for fp, _c in assembled(b, nl):
        name = str(fp.GetFPID().GetLibItemName())
        rot, off, src = correction(name)
        dx, dy = offset(fp, off)
        out.append((fp.GetReference(), name, rot, f"{dx} {dy}", src))
    return sorted(out, key=lambda r: natural(r[0]))


def write_csv(path, header, rows):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header)
    w.writerows(rows)
    with open(path, "w") as fh:
        fh.write(buf.getvalue())


def run(pcb, outdir):
    os.makedirs(outdir, exist_ok=True)
    files = gerbers(pcb, outdir)
    b, nl = K.LoadBoard(pcb), Netlist.load(NET)
    write_csv(os.path.join(outdir, f"{NAME}-bom.csv"), ["Comment", "Designator", "Footprint", "LCSC"], bom_rows(b, nl))
    write_csv(os.path.join(outdir, f"{NAME}-cpl.csv"), ["Designator", "Mid X", "Mid Y", "Layer", "Rotation"], cpl_rows(b, nl))
    write_csv(os.path.join(outdir, f"{NAME}-cpl-corrections.csv"),
              ["Designator", "Footprint", "Rotation added", "Offset (dx dy mm)", "Source"], corrections_table(b, nl))
    return files


if __name__ == "__main__":
    print("\n".join(run(PCB, sys.argv[1] if len(sys.argv) > 1 else OUT)))
