#!/usr/bin/env bash
# Renders of the routed board into ../out/render (run inside `nix develop .#hardware`).
# Shape from leaf-gw hardware/board/layout/render.sh (MIT, Stephen Bouche).
#
# - 3D views of both sides in every JLCPCB mask colour (colors.py), plus an
#   angled view each, in out/render/colors, for whoever picks the order colour;
# - 2D plots of each layer.
# Upstream's custom 3D models aren't in the repo: colors.py swaps in KiCad's
# stock ones where they fit. J1, J3 and J4 have none and show as pads; J2 uses
# Molex's STEP if it's in ~/src/datasheets/volvo-harness-box/.
cd "$(dirname "$0")" || exit 1
out=../out/render
pcb=harness_box.kicad_pcb
[ -n "${KICAD10_3DMODEL_DIR:-}" ] || { echo "KICAD10_3DMODEL_DIR unset: run inside 'nix develop .#hardware'" >&2; exit 1; }
tmp=$(mktemp -d) && trap 'rm -rf "$tmp"' EXIT
cp harness_box.kicad_pro fp-lib-table "$tmp"/ 2>/dev/null
rm -rf "$out" && mkdir -p "$out/colors"
for name in $(kicad-python colors.py "$pcb" "$tmp"); do
  cp harness_box.kicad_pro "$tmp/$name.kicad_pro"
  for side in top bottom; do
    kicad-cli pcb render --use-board-stackup-colors --side $side --width 1600 --height 900 --quality high \
      --background opaque -o "$out/colors/$name-$side.png" "$tmp/$name.kicad_pcb" >/dev/null
  done
  kicad-cli pcb render --use-board-stackup-colors --rotate "-45,0,30" --perspective --width 1600 --height 900 \
    --quality high --background opaque -o "$out/colors/$name-angle.png" "$tmp/$name.kicad_pcb" >/dev/null
done
plot() {  # name, layers
  kicad-cli pcb export svg --mode-single --fit-page-to-board --exclude-drawing-sheet -l "$2" -o "$out/$1.svg" "$pcb" >/dev/null
}
plot top-copper F.Cu,F.Silkscreen,F.Mask,Edge.Cuts
plot bottom-copper B.Cu,B.Silkscreen,Edge.Cuts
plot inner-gnd In1.Cu,Edge.Cuts
plot inner-gnd-power In2.Cu,Edge.Cuts
plot assembly F.Fab,F.Silkscreen,Edge.Cuts
ls "$out" "$out/colors"
