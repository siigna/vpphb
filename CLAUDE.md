# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

A KiCad 10 hardware design (no firmware, no software yet): a passive comma-style
harness box for Volvo/Polestar ADAS cameras. Upstream is
`github.com/jericho-adler/volvo-polestar-passthrough-harness-box` (Jericho Adler).
The user is reworking it on the **local-only `leaf-gw-port` branch** to the
standard of their own project leaf-gw (`~/src/github/esc-argot/leaf-gw`, MIT).

**Read `port/BRIEF.md` in full before doing anything.** It holds the measured
design description, the open problems, what "like leaf-gw" means, the phased
plan with its "Ask" stop points, and the leaf-gw lessons from ordering at JLC.

## Ground rules (from the brief)

- Never push to upstream. Push, fork, PR, ordering, or contacting the upstream
  author only when the user says so. Committing on the branch is fine.
- License is **CERN-OHL-S-2.0** (strongly reciprocal): derived designs stay
  CERN-OHL-S with sources. Code copied from leaf-gw keeps its MIT notice;
  credit upstream in an `ATTRIBUTION.md`.
- Every change states its test; every new check is mutation-tested (a mutation
  of the real design must make it fail for the intended reason).
- Tools come from a Nix flake dev shell, not the host (`kicad-cli` is not on
  the host PATH).
- Bench testing only; car testing is the user's decision.
- Treat items in BRIEF section 2 as "to verify", not conclusions.

## Layout

- `SPEC.md`: the approved spec (Phase 1). Its "Proposed changes" P1-P8 and P11 are
  the only intended differences from upstream; `board/checks/equivalence.py`
  encodes them. A new design change means a SPEC entry plus a CHANGES entry.
- `board/schematic/`: the schematic as SKiDL code. Parts and LCSC numbers are in
  `parts.py`, plus one file per block. Upstream parts keep upstream's refs.
  `board/out/` is the generated netlist/BOM and is committed.
- `board/checks/`: `equivalence.py` (upstream netlist + P1-P8, P11), `safety.py`,
  `bom.py`, `test_mutations.py`. The checks are written from SPEC/datasheet pin
  numbers, never imported from the schematic code.
- `PCB Files/`: upstream's KiCad project, kept as the baseline. Its footprints
  and symbols were extracted into `My_Components.pretty`, `Footprints.pretty`
  and `*.kicad_sym` (with `port/tools/`), and the new board code uses them.
  `.kicad_prl` is per-user editor state; don't commit it.
- `port/`: `BRIEF.md` (plan, decisions in §6) and `facts/` (upstream netlist,
  BOM, DRC/ERC summary, the recovered review).
- `3D models/`: upstream STEP, render, and the case (`Case/*.3mf`).
- The README still describes the old dual-input design (SPEC P10, not fixed yet).

## Commands

```bash
nix develop .#hardware --command ./board/check.sh            # build + all schematic checks
nix develop .#hardware --command ./board/check.sh --update   # after editing board/schematic: rewrite board/out/
nix flake check -L                                           # same, sandboxed (builds on steammachine)
# one mutation test
nix develop .#hardware --command bash -c 'cd board/checks && python3 test_mutations.py ../out/harness_box.net ../out/bom_jlcpcb.csv Mutations.test_relay_nc_no_swapped'
```

`test_mutations.py` takes existing files as net, BOM, upstream netlist, and any
other arg as a test name. The upstream-design test skips without the third file
(`kicad-cli sch export netlist` of `PCB Files/`); `check.sh` makes one.

Upstream DRC/ERC (`kicad-cli pcb drc` / `sch erc --severity-all` on
`PCB Files/`): at `1fdde83` it was DRC 32 / ERC 83. With the extracted libraries
it is DRC 12 (8 silk-edge, 4 co-located vias) / ERC 10 (K1/CR1 pin types).

Long builds (freerouting) run on `ssh steammachine`. Wait on a done-marker
file, never on `pgrep -f`. Clone outside reference repos (e.g. `commaai/panda`)
into `~/src/github/<owner>/<repo>`. Keep datasheet PDFs out of git.
