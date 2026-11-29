# Attribution

## Upstream design

The harness box design (schematic, board, 3D models, case) is by **Jericho
Adler**: <https://github.com/jericho-adler/volvo-polestar-passthrough-harness-box>,
licensed CERN-OHL-S-2.0 (see LICENSE). This rework is a modified version of
it, and stays under CERN-OHL-S-2.0. `3D models/Case/Top_relief.3mf` is
upstream's `Top.3mf` with one boss relieved (`board/enclosure/notch_lid.py`).

## comma.ai harness box

The switch, SBU and ignition circuits match comma's open harness box
(`harness/v3/Harness_Box.pdf`, <https://github.com/commaai/hardware>). The
comma-power change in SPEC.md (P1) follows it.

## Volvo VCU1 pinout

The 4/338.EB pin functions in SPEC.md come from Volvo VIDA wiring data, through
Paper's reference design (paper5590/openpilot) and its T-harness wiki.

## Code copied from leaf-gw (MIT)

These files are copied or adapted from leaf-gw (Stephen Bouche,
`hardware/board/`) and keep its MIT
license, reproduced below:

- `board/checks/netlist.py` (copied)
- `board/checks/bom.py`, `board/schematic/board.py`, `board/check.sh`, `board/check_layout.sh`, `flake.nix`,
  `board/layout/fab.py`, `board/layout/colors.py`, `board/layout/render.sh` (adapted)

```text
MIT License

Copyright (c) 2026 Stephen Bouche

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

---

The ESCargot name and snail logo (including hardware/board/art/) are not
covered by the license above. They are Copyright (c) 2026 Stephen Bouche, all
rights reserved, except that boards built unmodified from this repository's
hardware files may carry the logo as it appears in those files. Remove the logo
from modified designs and from anything else derived from this repository.
```
