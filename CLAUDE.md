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

- `PCB Files/Passthrough_HarnessBox_Final.kicad_{sch,pcb,pro}`: the upstream
  design, the source of truth. Single sheet. Footprints come from a
  `My_Components` library that is **not in the repo**; they exist only embedded
  in the `.kicad_pcb` (source of the 20 DRC/ERC footprint-link findings).
  `.kicad_prl` is per-user editor state, not source.
- `3D models/`: STEP + render, and the case as `Case/Top.3mf` / `Bottom.3mf`.
- `port/facts/`: extracted facts the brief relies on: `netlist.txt` (every net
  of the schematic), `bom_from_schematic.csv`, `drc_erc_summary.txt`, and the
  upstream design review that the author deleted
  (`design_review_2026-08-06.recovered.md`).
- **README and the recovered review describe parts not in the schematic**
  (VBAT/VOBD dual input, STPS2H100ZFY OR-ing, second SMAJ16A, Phoenix J5/J6).
  Trust the netlist; ask the user which is the intent.

## Design in one paragraph (from the netlist)

J3 (CAR side) and J4 (camera side) are JAE MX34032NF4 connectors, mostly copper pass-through.
K1 (Omron G5V-2-H1, coil straight across VIN/GND) NC contacts join VCU↔CAMERA
when unpowered. When powered, the VCU lines go to J1 (USB-C to the comma device) and to two DG419
switches (U1/U2, IN = SBU1). These rejoin the bus with SBU1 low, or split it and
terminate the camera side with R4 when SBU1 is high. Q1 pulls SBU2 low on IGN.
Power comes only from J2 (Molex, pin 4 VIN / pin 3 GND, D9 SMAJ16A). There is no MCU. The comma device does
the man-in-the-middle in software.

## Commands

No build, lint or test pipeline exists yet (the brief plans `check.sh` /
`check_layout.sh` in leaf-gw's shape). For now, regenerate facts with the leaf-gw
hardware shell:

```bash
nix develop ~/src/github/esc-argot/leaf-gw#hardware --command bash -c '
  kicad-cli sch export netlist -o /tmp/net.net "PCB Files/Passthrough_HarnessBox_Final.kicad_sch"
  kicad-cli pcb drc --severity-all --format json -o /tmp/drc.json "PCB Files/Passthrough_HarnessBox_Final.kicad_pcb"
  kicad-cli sch erc --severity-all --format json -o /tmp/erc.json "PCB Files/Passthrough_HarnessBox_Final.kicad_sch"'
```

Baseline at upstream `1fdde83`: DRC 32 (20 lib footprint, 8 silk-edge, 4
co-located vias), 0 unconnected. ERC 83 (53 lib symbol, 20 footprint link, 10
pin-type on K1/CR1).

Long builds (freerouting) run on `ssh steammachine`. Wait on a done-marker
file, never on `pgrep -f`. Clone outside reference repos (e.g. `commaai/panda`)
into `~/src/github/<owner>/<repo>`. Keep datasheet PDFs out of git.
