#!/usr/bin/env bash
# Harness box, board-level checks (SPEC.md Phase 3). Run inside
# `nix develop .#hardware`. Shape from leaf-gw hardware/board/check_layout.sh
# (MIT, Stephen Bouche).
#
#   ./check_layout.sh             check the committed board and fab outputs
#   ./check_layout.sh --update    rewrite out/fab from the committed board first
#   ./check_layout.sh --rebuild   also build a fresh board (freerouting) and check it
#
# No `set -e`: every stage runs and reports, the exit code says if any failed.
# A missing tool skips its stages and says so.
cd "$(dirname "$0")" || exit 1
here=$PWD
export PYTHONDONTWRITEBYTECODE=1
pcb=layout/harness_box.kicad_pcb
for t in kicad-python kicad-cli; do
  command -v $t >/dev/null || { echo "SKIP board-layout: $t missing (run inside 'nix develop .#hardware')"; exit 0; }
done
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
fail=0
stage() { echo "== $1"; }

drc_ok() {  # drc_ok BOARD JSON: zero violations of any severity, zero unconnected
  kicad-cli pcb drc --severity-all --format json -o "$2" "$1" >/dev/null 2>&1
  python3 - "$2" <<'PY'
import collections, json, sys
d = json.load(open(sys.argv[1]))
v = collections.Counter(x["type"] for x in d["violations"])
print(f"   violations {dict(v) or 0}, unconnected {len(d['unconnected_items'])}")
for x in d["violations"][:10] + d["unconnected_items"][:10]:
    print("    ", x.get("type", "unconnected"), [i["description"][:60] for i in x["items"]])
sys.exit(1 if v or d["unconnected_items"] else 0)
PY
}

if [ "${1:-}" = "--update" ]; then
  stage "fab outputs from the committed board"
  (cd layout && kicad-python fab.py >/dev/null) || fail=1
fi

stage "DRC (kicad-cli, the project's rules): every severity, and unconnected items"
drc_ok "$pcb" "$tmp/drc.json" || fail=1

stage "layout checks: parity, plane + In2 pour, return vias, VIN width, thermals, new GND vias, silk"
(cd checks && kicad-python layout.py "$here/$pcb") || fail=1
(cd layout && kicad-python build.py --selftest && kicad-python placement.py --selftest) || fail=1

stage "mutation tests (the layout checks bite)"
(cd checks && kicad-python test_layout_mutations.py "$here/$pcb" 2>&1 | grep -v "Debug:" | tail -3; exit "${PIPESTATUS[0]}") || fail=1

stage "the relieved lid (3D models/Case/Top_relief.3mf) is what notch_lid.py makes"
(cd enclosure && kicad-python notch_lid.py "$tmp/lid.3mf" >/dev/null) || fail=1
cmp -s "$tmp/lid.3mf" "../3D models/Case/Top_relief.3mf" || { echo "   Top_relief.3mf is stale: (cd board/enclosure && kicad-python notch_lid.py)"; fail=1; }

stage "the case (3D models/Case) vs the board, and its mutations"
(cd checks && kicad-python enclosure.py "$here/$pcb") || fail=1
(cd checks && kicad-python test_enclosure_mutations.py "$here/$pcb" 2>&1 | grep -v "Debug:" | tail -3; exit "${PIPESTATUS[0]}") || fail=1

stage "fab outputs match the board (byte for byte)"
(cd layout && kicad-python fab.py "$tmp/fab" >/dev/null) || fail=1
for f in "$tmp"/fab/*.csv "$tmp"/fab/*.zip "$tmp"/fab/gerbers/*; do
  rel=${f#"$tmp"/fab/}
  cmp -s "$f" "out/fab/$rel" || { echo "   out/fab/$rel is stale: ./check_layout.sh --update"; fail=1; }
done

stage "fab BOM = schematic BOM, every line with an LCSC number; CPL = BOM parts"
python3 - out/fab/harness_box-bom.csv out/bom_jlcpcb.csv out/fab/harness_box-cpl.csv <<'PY' || fail=1
import csv, re, sys
fab, sch, cpl = (list(csv.reader(open(p))) for p in sys.argv[1:4])
bad = []
if fab[0] != ["Comment", "Designator", "Footprint", "LCSC"]:
    bad.append(f"fab BOM header {fab[0]}")
if sorted(map(tuple, fab[1:])) != sorted(map(tuple, sch[1:])):
    bad.append(f"fab BOM != schematic BOM: {sorted(set(map(tuple, fab[1:])) ^ set(map(tuple, sch[1:])))}")
bad += [f"no LCSC: {r}" for r in fab[1:] if not re.fullmatch(r"C\d+", r[3])]
refs = {x for r in fab[1:] for x in r[1].split(",")}
if refs != {r[0] for r in cpl[1:]}:
    bad.append(f"CPL vs BOM parts: {sorted(refs ^ {r[0] for r in cpl[1:]})}")
print("   " + ("; ".join(bad) if bad else f"{len(fab) - 1} BOM lines, {len(refs)} parts, all in the CPL"))
sys.exit(1 if bad else 0)
PY

stage "CPL in the Gerbers' frame: positions = KiCad's own export + the recorded offsets"
kicad-cli pcb export pos --format csv --units mm --side front -o "$tmp/pos.csv" "$pcb" >/dev/null 2>&1 || fail=1
python3 - out/fab/harness_box-cpl.csv "$tmp/pos.csv" out/fab/harness_box-cpl-corrections.csv <<'PY' || fail=1
import csv, math, sys
cpl = {r["Designator"]: r for r in csv.DictReader(open(sys.argv[1]))}
pos = {r["Ref"]: r for r in csv.DictReader(open(sys.argv[2]))}
cor = {r["Designator"]: r for r in csv.DictReader(open(sys.argv[3]))}
bad = []
for ref, r in cpl.items():
    if ref not in pos:
        bad.append(f"{ref} not on the board's front"); continue
    x, y, a = float(pos[ref]["PosX"]), float(pos[ref]["PosY"]), float(pos[ref]["Rot"])
    dx, dy = map(float, cor[ref]["Offset (dx dy mm)"].split())
    t = math.radians(a)
    # pos export is already Y-up; the offset is in the footprint's (Y-down) frame
    ex, ey = x + dx * math.cos(t) + dy * math.sin(t), y - (-dx * math.sin(t) + dy * math.cos(t))
    cx, cy = float(r["Mid X"].rstrip("mm")), float(r["Mid Y"].rstrip("mm"))
    if abs(cx - ex) > 0.001 or abs(cy - ey) > 0.001:
        bad.append(f"{ref}: CPL ({cx}, {cy}), KiCad + offset ({ex:.4f}, {ey:.4f})")
    if abs((float(r["Rotation"]) - a - float(cor[ref]["Rotation added"])) % 360) > 0.01:
        bad.append(f"{ref}: CPL rotation {r['Rotation']} != KiCad {a} + {cor[ref]['Rotation added']}")
print("   " + ("; ".join(bad) if bad else f"{len(cpl)} parts placed where KiCad has them"))
sys.exit(1 if bad else 0)
PY

if [ "${1:-}" = "--rebuild" ]; then
  stage "reproducible: a fresh build (freerouting) passes the same checks"
  (cd layout && kicad-python build.py "$tmp/re" > "$tmp/build.log" 2>&1) || { tail -5 "$tmp/build.log"; fail=1; }
  grep "^try" "$tmp/build.log"
  if [ -f "$tmp/re/harness_box.kicad_pcb" ]; then
    drc_ok "$tmp/re/harness_box.kicad_pcb" "$tmp/re/drc.json" || fail=1
    (cd checks && kicad-python layout.py "$tmp/re/harness_box.kicad_pcb") || fail=1
    (cd checks && kicad-python enclosure.py "$tmp/re/harness_box.kicad_pcb") || fail=1
  fi
fi

[ $fail -eq 0 ] && echo "board-layout: all checks passed" || echo "board-layout: FAILED"
exit $fail
