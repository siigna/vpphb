#!/usr/bin/env bash
# Harness box, schematic-level checks (SPEC.md Phase 2). Run inside
# `nix develop .#hardware`; `nix flake check` runs it as `board-schematic`.
# Shape from leaf-gw hardware/board/check.sh (MIT, Stephen Bouche).
#
#   ./check.sh            build + check; fails if out/ is stale
#   ./check.sh --update   rebuild and rewrite out/ first
#
# No `set -e`: every stage runs and reports, the exit code says if any failed.
cd "$(dirname "$0")" || exit 1
here=$PWD
export PYTHONDONTWRITEBYTECODE=1
if [ -z "${KICAD9_SYMBOL_DIR:-}" ] || [ -z "${KICAD9_FOOTPRINT_DIR:-}" ]; then
  echo "KICAD9_SYMBOL_DIR/KICAD9_FOOTPRINT_DIR unset: run inside 'nix develop .#hardware'" >&2
  exit 1
fi
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
fail=0
stage() { echo "== $1"; }

stage "schematic build + SKiDL ERC"
# SKiDL drops .erc/.log/_sklib.py in its cwd: keep them out of the tree
(cd "$tmp" && python3 "$here/schematic/board.py" "$tmp/out" 2>"$tmp/skidl.log") || { cat "$tmp/skidl.log"; fail=1; }
grep -E "^ERC (WARNING|ERROR)" "$tmp/skidl.log"

if [ "${1:-}" = "--update" ]; then
  mkdir -p out && cp "$tmp"/out/* out/
fi

stage "committed out/ matches the schematic"
for f in "$tmp"/out/*; do
  cmp -s "$f" "out/$(basename "$f")" || { diff -u "out/$(basename "$f")" "$f" | head -40; echo "out/ is stale: ./check.sh --update"; fail=1; }
done
for f in out/*; do
  [ -f "$f" ] && [ ! -e "$tmp/out/$(basename "$f")" ] && { echo "$f is not produced by the schematic"; fail=1; }
done

stage "netlist equals upstream + SPEC.md P1, P4-P8, P11-P14"
(cd checks && python3 equivalence.py "$here/out/harness_box.net") || fail=1

stage "safety-net checks"
(cd checks && python3 safety.py "$here/out/harness_box.net") || fail=1

stage "BOM + footprint checks"
(cd checks && python3 bom.py "$here/out/harness_box.net" "$here/out/bom_jlcpcb.csv") || fail=1

stage "mutation tests (the checks bite)"
up=""
if command -v kicad-cli >/dev/null; then
  kicad-cli sch export netlist -o "$tmp/upstream.net" "$here/../PCB Files/Passthrough_HarnessBox_Final.kicad_sch" >/dev/null 2>&1 && up="$tmp/upstream.net"
fi
[ -n "$up" ] || echo "SKIP upstream-design test: kicad-cli missing or export failed"
(cd checks && python3 test_mutations.py "$here/out/harness_box.net" "$here/out/bom_jlcpcb.csv" $up 2>&1 | tail -3; exit "${PIPESTATUS[0]}") || fail=1

[ $fail -eq 0 ] && echo "board-schematic: all checks passed" || echo "board-schematic: FAILED"
exit $fail
