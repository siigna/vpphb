# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

A KiCad 10 hardware design (no firmware, no software yet): a passive comma-style
harness box for Volvo/Polestar CMA, inline on the VCU1 connector. Upstream is
`github.com/jericho-adler/volvo-polestar-passthrough-harness-box` (Jericho Adler).
The user is reworking it on the **`board-as-code` branch** (pushed by the user to
their fork, remote `origin` = `siigna/vpphb`; `upstream` = Jericho's repo) to the
standard of their own project leaf-gw (`~/src/github/esc-argot/leaf-gw`, MIT).

**Read `port/BRIEF.md` in full before doing anything.** It holds the measured
design description, the open problems, what "like leaf-gw" means, the phased
plan with its "Ask" stop points, and the leaf-gw lessons from ordering at JLC.

## Ground rules (from the brief)

- Never push to `upstream`. Push (even to `origin`), PR, ordering, or contacting
  the upstream author only when the user says so. Committing on the branch is fine.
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

- `board/ORDER.md`, `board/BRINGUP.md`, `board/PIGTAIL.md`: JLC options and placement-preview table; bench bring-up with pass criteria; the VCU1 pigtail spec for a cable supplier.
- `SPEC.md`: the approved spec (Phase 1, revised by design reviews 1-2). Its "Proposed changes" P1, P4-P8 and P11-P15 are
  the only intended differences from upstream; `board/checks/equivalence.py`
  encodes the netlist ones (P15 is a value change, checked in `safety.py`). A
  new design change means a SPEC entry plus an entry in `CHANGES` in
  `board/checks/equivalence.py`.
- `board/layout/`: the board (`harness_box.kicad_pcb`, committed) and its build. `board/footprints/harness_box.pretty`: J1-J4 with the edge-overhanging silk trimmed, and D9's SMAJ16A with a cathode band added. `board/out/fab/`: Gerbers, JLC BOM/CPL.
- `board/schematic/`: the schematic as SKiDL code. Parts and LCSC numbers are in
  `parts.py`, plus one file per block. Upstream parts keep upstream's refs.
  `board/out/` is the generated netlist/BOM and is committed.
- `board/checks/`:
  - schematic: `equivalence.py` (upstream netlist + P1, P4-P8, P11-P14),
    `safety.py`, `bom.py`, `test_mutations.py`;
  - board: `layout.py`, `test_layout_mutations.py`;
  - case: `enclosure.py` (+ `m3f.py`), `test_enclosure_mutations.py`;
  - `netlist.py` is the netlist parser.

  The checks are written from SPEC and datasheet pin numbers, never imported
  from the schematic code.
- `PCB Files/`: upstream's KiCad project, kept as the baseline. Its footprints
  and symbols were extracted into `My_Components.pretty`, `Footprints.pretty`
  and `*.kicad_sym` (with `port/tools/`), and the new board code uses them.
  `.kicad_prl` is per-user editor state; don't commit it.
- `research/flexray/NOTES.md`: FlexRay research (VCU1's branches, tools, plan). Not part of the board.
- `port/`: `BRIEF.md` (plan, decisions in §6) and `facts/` (upstream netlist,
  BOM, DRC/ERC summary, the recovered review).
- `3D models/`: upstream STEP, render, and the case (`Case/*.3mf`), which is kept (the lid as `Top_relief.3mf`, upstream's with one boss relieved by `board/enclosure/notch_lid.py`) and checked against the board by `board/checks/enclosure.py`. A stdlib 3MF reader is in `m3f.py`; the meshes are in different frames, and the check registers them on the two screw holes.
- README: upstream's text, with the technical description updated to the built design (SPEC P10).

## Design in one paragraph

The box sits on Volvo's **VCU1 connector 4/338.EB**; SPEC.md has the VIDA pin table.
- **Connectors:** J4 (JAE MX34032NF4) takes the car harness plug. J3 reaches
  the VCU through a plug-to-plug pigtail.
- **Bus:** only Mid 1 CAN (pins 19/20) is intercepted.
- **Bypass:** K1 (G5V-2-H1) has its coil on +15 (pin 25). Ignition off or no
  power means its NC contacts join the bus in copper. With K1 energized, the
  VCU side goes to the comma (J1 A2/A3) and to two DG419LE switches (IN =
  SBU1). They rejoin the bus with SBU1 low, or split it with SBU1 high and
  terminate each side.
- **Ignition:** Q1 pulls SBU2 low on +15.
- **Power and ground** come only from J2, which is comma power from the OBD
  port.
- **Pins 13 and 26 are copper only.** 13 is the VCU's sensor-ground output and
  26 is the VCU's +30 feed. Never tie them to board GND or VIN. A safety check
  enforces this. They are why SPEC P2/P3 were withdrawn.

There is no MCU. The comma device does the man-in-the-middle in software.

## Commands

```bash
nix develop .#hardware --command ./board/check.sh            # build + all schematic checks
nix develop .#hardware --command ./board/check.sh --update   # after editing board/schematic: rewrite board/out/
nix flake check -L                                           # check.sh and check_layout.sh, sandboxed (builds on steammachine)
# one mutation test
nix develop .#hardware --command bash -c 'cd board/checks && python3 test_mutations.py ../out/harness_box.net ../out/bom_jlcpcb.csv Mutations.test_relay_nc_no_swapped'
```

Layout (Phase 3):

```bash
nix develop .#hardware --command ./board/check_layout.sh             # DRC, layout + enclosure checks and mutations, fab outputs, CPL frame
nix develop .#hardware --command ./board/check_layout.sh --update    # rewrite board/out/fab from the committed board
nix develop .#hardware --command ./board/check_layout.sh --rebuild   # also a fresh freerouting build (~2-8 min)
nix develop .#hardware --command bash -c 'cd board/layout && kicad-python build.py'   # rebuild board/layout/harness_box.kicad_pcb
nix develop .#hardware --command ./board/layout/render.sh   # board/out/render: every JLC mask colour x top/bottom/angle, 2D plots (~4 min)
```

Renders: `colors.py` writes one board copy per JLC mask/finish into the existing
stackup and swaps KiCad stock 3D models in for upstream's (not in the repo).
J2 uses Molex's STEP from `~/src/datasheets/volvo-harness-box/` if present
(offset worked out from the STEP's own tail positions). J1/J3/J4 have no model.

`build.py` patches upstream's hand-routed board instead of regenerating it:
- `renet.py` re-nets upstream's copper onto the netlist.
- `placement.py` holds the new parts' positions as data, with a `--search`
  helper.
- `routes.py` holds the fixed routes freerouting failed, each with its reason.
- freerouting does the rest. It isn't deterministic, so validity reproduces,
  not bytes. Only a fully DRC-clean board is written.

pcbnew gotchas hit here:
- `b.Delete`, not `b.Remove`: a removed item's wrapper segfaults later.
- Copy coordinates out of `VECTOR2I` before an SES import; the import deletes
  the tracks they point into.
- KiCad 9+ copper layer IDs aren't contiguous.
- freerouting routes on DSN "power" layers, so In1 needs an explicit keepout.

`test_mutations.py` takes existing files as net, BOM, upstream netlist, and any
other arg as a test name. The upstream-design test skips without the third file
(`kicad-cli sch export netlist` of `PCB Files/`); `check.sh` makes one.

Upstream DRC/ERC (`kicad-cli pcb drc` / `sch erc --severity-all` on
`PCB Files/`): at `1fdde83` it was DRC 32 / ERC 83. With the extracted libraries
it is DRC 12 (8 silk-edge, 4 co-located vias) / ERC 10 (K1/CR1 pin types).

Long builds (freerouting) run on `ssh steammachine`. Wait on a done-marker
file, never on `pgrep -f`. Clone outside reference repos (e.g. `commaai/panda`)
into `~/src/github/<owner>/<repo>`. Keep datasheet PDFs and the VIDA screenshots out of git (`~/src/datasheets/volvo-harness-box/`).
