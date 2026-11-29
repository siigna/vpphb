# Adapted from leaf-gw hardware/board/checks/bom.py
# (MIT, Copyright (c) 2026 Stephen Bouche; see ATTRIBUTION.md).
"""BOM and footprint checks.

    python3 bom.py harness_box.net bom_jlcpcb.csv

BOM: every part has an LCSC number and a JLC library type, designators are
unique, and the JLCPCB CSV lists exactly the netlist's parts.
Footprints: every footprint exists (KiCad library or the project libraries in
`PCB Files/`) and has a pad for every pin the netlist connects.
"""

import csv
import math
import os
import re
import sys
from collections import Counter

from netlist import Netlist

HERE = os.path.dirname(os.path.abspath(__file__))
PCB_FILES = os.path.join(HERE, "..", "..", "PCB Files")
PROJECT_LIBS = {lib: os.path.join(PCB_FILES, lib + ".pretty") for lib in ("My_Components", "Footprints")}
PROJECT_LIBS["harness_box"] = os.path.join(HERE, "..", "footprints", "harness_box.pretty")


def read_bom(path):
    with open(path, newline="") as f:
        return list(csv.reader(f))


def check_bom(nl, rows):
    f = []
    dup = [r for r, n in Counter(nl.refs).items() if n > 1]
    if dup:
        f.append(f"duplicated designators in netlist: {dup}")
    for ref, c in nl.comps.items():
        fields = c["fields"]
        if not re.fullmatch(r"C\d+", fields.get("LCSC", "")):
            f.append(f"{ref}: no LCSC part number")
        elif fields.get("JLC") not in ("basic", "preferred", "extended"):
            f.append(f"{ref}: JLC library type missing")
        if not fields.get("MPN"):
            f.append(f"{ref}: no MPN")
    if not rows or rows[0] != ["Comment", "Designator", "Footprint", "LCSC"]:
        f.append("BOM header is not Comment,Designator,Footprint,LCSC")
        return f
    listed = []
    for row in rows[1:]:
        comment, refs, fp, lcsc = row
        if not re.fullmatch(r"C\d+", lcsc) or not comment or not fp:
            f.append(f"BOM line {row}: missing comment/footprint/LCSC")
        for ref in refs.split(","):
            listed.append(ref)
            c = nl.comps.get(ref)
            if c and c["fields"].get("LCSC") != lcsc:
                f.append(f"BOM {ref}: LCSC {lcsc} differs from netlist {c['fields'].get('LCSC')}")
    dup = [r for r, n in Counter(listed).items() if n > 1]
    if dup:
        f.append(f"duplicated designators in BOM: {dup}")
    if set(listed) != set(nl.comps):
        f.append(f"BOM vs netlist: missing {sorted(set(nl.comps) - set(listed))}, extra {sorted(set(listed) - set(nl.comps))}")
    return f


# Every part, exactly, as SPEC.md's BOM table says (written from it, not from
# schematic/parts.py): catches a value or variant swap that prefix checks pass.
EXPECTED = {  # ref: (MPN, LCSC)
    "U1": ("DG419LEDY-T1-GE4", "C2673265"), "U2": ("DG419LEDY-T1-GE4", "C2673265"),
    "Q1": ("DMN3200U-7", "C461018"),
    "Q2": ("2N7002", "C8545"), "Q3": ("2N7002", "C8545"), "Q4": ("2N7002", "C8545"),
    "D9": ("SMAJ16A", "C74561"), "K1": ("G5V-2-H1 DC12", "C128021"),
    "CR1": ("1N4148W-7-F", "C83528"), "D10": ("1N4148W-7-F", "C83528"),
    "D1": ("PESD1CAN,215", "C15771"), "D2": ("PESD1CAN,215", "C15771"),
    "D3": ("PESD1CAN,215", "C15771"), "D8": ("PESD1CAN,215", "C15771"),
    "D6": ("BZT52C13", "C21570"), "D7": ("BZT52C5V6", "C2119"),
    "C1": ("CC0603KRX7R9BB104", "C14663"), "C2": ("CC0603KRX7R9BB104", "C14663"),
    "J1": ("DX07S024XJ1R1100", "C134113"), "J2": ("2125280400", "C5354889"),
    "J3": ("MX34032NF4", "C5359473"), "J4": ("MX34032NF4", "C5359473"),
    "R1": ("ESR03EZPJ102", "C253329"), "R7": ("ESR03EZPJ102", "C253329"),
    "R2": ("ESR03EZPJ121", "C2846664"), "R3": ("ESR03EZPJ121", "C2846664"),
    "R4": ("ESR03EZPJ121", "C2846664"), "R5": ("ESR03EZPJ121", "C2846664"),
    "R6": ("0603WAF4702T5E", "C25819"), "R8": ("0603WAF4702T5E", "C25819"),
    "R9": ("0603WAF4702T5E", "C25819"), "R10": ("0603WAF4702T5E", "C25819"),
    "R12": ("0603WAF4702T5E", "C25819"), "R13": ("0603WAF4702T5E", "C25819"),
    "R11": ("0603WAF1002T5E", "C25804"),
}


def check_parts(nl):
    f = []
    for ref in sorted(set(EXPECTED) | set(nl.comps)):
        fields = nl.comps.get(ref, {}).get("fields", {})
        got = (fields.get("MPN"), fields.get("LCSC"))
        if got != EXPECTED.get(ref):
            f.append(f"{ref}: MPN/LCSC {got}, SPEC says {EXPECTED.get(ref)} (JLC places by the LCSC number)")
    return f


def pads_of(fp):
    """{pad number: (x, y)} from a .kicad_mod (footprint frame, mm)."""
    with open(footprint_file(fp)) as fh:
        t = fh.read()
    return {m.group(1): (float(m.group(2)), float(m.group(3)))
            for m in re.finditer(r'\(pad\s+"([^"]+)"[^(]*\(at\s+([-\d.]+)\s+([-\d.]+)', t)}


def pads_with_holes(fp):
    """[(pad number, (x, y))] for every pad, including unnumbered NPTH pegs."""
    with open(footprint_file(fp)) as fh:
        t = fh.read()
    return [(m.group(1), (float(m.group(2)), float(m.group(3))))
            for m in re.finditer(r'\(pad\s+"([^"]*)"[^(]*\(at\s+([-\d.]+)\s+([-\d.]+)', t)]


def lines_of(fp):
    """F.SilkS / F.Fab line segments ((x0, y0), (x1, y1)) of a footprint."""
    with open(footprint_file(fp)) as fh:
        t = fh.read()
    out = []
    for m in re.finditer(r'\(fp_line\s*\(start ([-\d.]+) ([-\d.]+)\)\s*\(end ([-\d.]+) ([-\d.]+)\)(.*?)\(layer "(F\.SilkS|F\.Fab)"\)', t, re.S):
        out.append(((float(m.group(1)), float(m.group(2))), (float(m.group(3)), float(m.group(4)))))
    return out


def cathode_side(seg, p1, p2, mid):
    """A line across the body (perpendicular to pad 1 -> pad 2) between the
    middle and pad 1, nearer pad 1's side: a cathode band."""
    (x0, y0), (x1, y1) = seg
    ax, ay = p2[0] - p1[0], p2[1] - p1[1]  # body axis
    L = math.hypot(ax, ay)
    along = abs((x1 - x0) * ax + (y1 - y0) * ay) / L
    across = math.hypot(x1 - x0, y1 - y0)
    if across < 0.3 or along > 0.2 * across:  # not across the body
        return False
    c = ((x0 + x1) / 2, (y0 + y1) / 2)
    t = ((c[0] - p1[0]) * ax + (c[1] - p1[1]) * ay) / L  # 0 at pad 1, L at pad 2
    return 0.0 <= t < L / 2


def near(a, b, tol=0.02):
    return abs(a - b) <= tol


def check_footprint_geometry(nl):
    """Pad numbers sit where the drawings put those pins, so datasheet pin
    numbers (used by every safety check) are the physical pins:
    - K1, Omron G5V-2 (K046-E1-06 p4): 7.62 mm between rows; pin n faces 17-n;
      the row pitch is 2.54 mm between pins 1, 4, 6, 8 (7.62, 5.08, 5.08 mm);
    - J3/J4, JAE SJ114407: pins 1-16 at 2.2 mm, pin 1 -> 16 = 33 mm; 17-32 a row
      3.5 mm nearer the edge, 17 offset 1.1 mm past pin 1;
    - U1/U2, SOIC-8: pins 1-4 one column at 1.27 mm, 5-8 the other, 8 facing 1."""
    f = []
    k = pads_of(nl.comps["K1"]["footprint"])
    dist = lambda a, b: math.hypot(a[0] - b[0], a[1] - b[1])  # noqa: E731
    row = [k[n] for n in ("1", "4", "6", "8")]
    ux, uy = (row[-1][0] - row[0][0]), (row[-1][1] - row[0][1])  # the row's direction
    L = math.hypot(ux, uy)
    for p in row:  # pins 1, 4, 6, 8 on one line
        if abs((p[0] - row[0][0]) * uy - (p[1] - row[0][1]) * ux) / L > 0.02:
            f.append("K1 pins 1, 4, 6, 8 aren't in one row")
            break
    for n in ("1", "4", "6", "8"):
        a, b = k[n], k[str(17 - int(n))]
        across = abs((b[0] - a[0]) * ux + (b[1] - a[1]) * uy) / L  # along the row: should be 0
        if not (near(dist(a, b), 7.62) and across < 0.02):
            f.append(f"K1 pin {n} doesn't face pin {17 - int(n)} across 7.62 mm")
    for a, b, d in (("1", "4", 7.62), ("4", "6", 5.08), ("6", "8", 5.08)):
        if not near(dist(k[a], k[b]), d):
            f.append(f"K1 pins {a}-{b} aren't {d} mm apart")
    for ref in ("J3", "J4"):
        j = pads_of(nl.comps[ref]["footprint"])
        for n in range(1, 16):
            if not (near(j[str(n)][1], j["1"][1]) and near(abs(j[str(n + 1)][0] - j[str(n)][0]), 2.2)):
                f.append(f"{ref} pin {n + 1} isn't 2.2 mm along from pin {n}")
        if not near(abs(j["16"][0] - j["1"][0]), 33.0):
            f.append(f"{ref} pin 1 -> 16 isn't 33 mm")
        if not (near(abs(j["17"][1] - j["1"][1]), 3.5) and near(abs(j["17"][0] - j["1"][0]), 1.1)
                and (j["17"][0] - j["1"][0]) * (j["16"][0] - j["1"][0]) < 0):
            f.append(f"{ref} pin 17 isn't 3.5 mm off pin 1's row, 1.1 mm past pin 1")
    # SOT-23 FETs (Q1-Q4): pins 1 and 2 share one side, pin 3 alone opposite and
    # centred between them (every gate rule in safety.py assumes G=1, S=2, D=3)
    for ref in ("Q1", "Q2", "Q3", "Q4"):
        q = pads_of(nl.comps[ref]["footprint"])
        a, b2, c = q["1"], q["2"], q["3"]
        if not (near(a[0], b2[0], 0.05) and not near(a[0], c[0], 0.5)
                and near(c[1], (a[1] + b2[1]) / 2, 0.05) and abs(a[1] - b2[1]) > 1.5):
            f.append(f"{ref}: SOT-23 pads aren't 1, 2 on one side and 3 alone opposite")
    # two-pad diodes: the cathode mark (a silk or fab line across the body) sits on pad 1's side
    for ref in ("D6", "D7", "D9", "D10", "CR1"):
        fp = nl.comps[ref]["footprint"]
        d = pads_of(fp)
        mid = ((d["1"][0] + d["2"][0]) / 2, (d["1"][1] + d["2"][1]) / 2)
        if not any(cathode_side(seg, d["1"], d["2"], mid) for seg in lines_of(fp)):
            f.append(f"{ref}: no cathode mark on pad 1's side ({fp})")
    # J2, Molex 212528-0400 (sales drawing 2125280000 rev C1, "PCB layout: 4 ckt
    # header", component side): circuits 1 (right) and 2 (left) on the row
    # nearer the Ø3.00 NPTH peg, 3 above 1 and 4 above 2, 3.00 mm pitch; the peg
    # 1.50 mm in from the left column and 4.30 mm past the 1-2 row
    j = pads_of(nl.comps["J2"]["footprint"])
    peg = next((xy for n, xy in pads_with_holes(nl.comps["J2"]["footprint"]) if n == ""), None)
    one, two, three, four = j["1"], j["2"], j["3"], j["4"]
    away = (one[1] - three[1])  # +3 if the far row has smaller y
    ok = (near(one[1], two[1]) and near(three[1], four[1]) and near(abs(away), 3.0)
          and near(one[0], three[0]) and near(two[0], four[0]) and near(abs(one[0] - two[0]), 3.0))
    if ok and peg is not None:
        toward = (peg[1] - one[1]) * (1 if away > 0 else -1)  # the peg lies past the 1-2 row, away from 3-4
        # component side, peg toward you: circuit 1 is to the right of 2
        right = (one[0] - two[0]) * (1 if away > 0 else -1)
        ok = near(toward, 4.30, 0.05) and near(abs(peg[0] - two[0]), 1.5, 0.05) and right > 0
    if not ok or peg is None:
        f.append("J2: pads 1-4 / the peg aren't where Molex's 212528-0400 drawing puts circuits 1-4")
    for ref in ("U1", "U2"):
        u = pads_of(nl.comps[ref]["footprint"])
        for a, b in (("1", "2"), ("2", "3"), ("3", "4"), ("8", "7"), ("7", "6"), ("6", "5")):
            if not (near(u[a][0], u[b][0]) and near(abs(u[a][1] - u[b][1]), 1.27)):
                f.append(f"{ref} pins {a}-{b} aren't 1.27 mm apart in one column")
        if not near(u["1"][1], u["8"][1]) or near(u["1"][0], u["8"][0]):
            f.append(f"{ref} pin 8 doesn't face pin 1")
    return f


def footprint_file(fp):
    lib, name = fp.split(":", 1)
    base = PROJECT_LIBS.get(lib) or os.path.join(os.environ.get("KICAD9_FOOTPRINT_DIR", ""), lib + ".pretty")
    return os.path.join(base, name + ".kicad_mod")


def check_footprints(nl):
    f = []
    for ref, c in sorted(nl.comps.items()):
        path = footprint_file(c["footprint"])
        if not os.path.exists(path):
            f.append(f"{ref}: footprint {c['footprint']} not found")
            continue
        with open(path) as fh:
            pads = set(re.findall(r'\(pad\s+"([^"]*)"', fh.read()))
        missing = set(nl.pins_of(ref)) - pads
        if missing:
            f.append(f"{ref}: pins {sorted(missing)} have no pad in {c['footprint']}")
    return f


def main(net, bom):
    nl = Netlist.load(net)
    bad = 0
    for name, fails in (("check_bom", check_bom(nl, read_bom(bom))), ("check_footprints", check_footprints(nl)),
                        ("check_parts", check_parts(nl)), ("check_footprint_geometry", check_footprint_geometry(nl))):
        print(("FAIL " if fails else "ok   ") + name)
        for msg in fails:
            print("     " + msg)
        bad += bool(fails)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
