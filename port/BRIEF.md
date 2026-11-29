# Brief: bring the Volvo/Polestar harness box to leaf-gw's standard

You are picking up a hardware project cold. Read this whole file before
touching anything. It says what the upstream design is (measured, not taken
from its README), what is wrong or unverified in it, what "like leaf-gw"
means concretely, and the order to work in.

Written 2026-11-28 from upstream commit `1fdde83`. Working branch:
`leaf-gw-port` (local only). Renamed `board-as-code` by the user on 2026-11-29
and pushed to their fork, `siigna/vpphb` (remote `origin`).

## Ground rules

> **Historical (2026-11-28).** This brief started the work. The current design
> is SPEC.md: it resolves §2's open problems and records every later decision.
> Since then: J3 is the VCU side and J4 the car harness (SPEC O11); the coil is
> on +15 through D10/Q2 (P11-P12); the branch is `board-as-code`; and
> `PART_CORRECTIONS` (§3) is `CORRECTIONS` in `board/layout/fab.py`.

- **This is someone else's repo** (`github.com/jericho-adler/volvo-polestar-passthrough-harness-box`).
  Work on the `board-as-code` branch (was `leaf-gw-port`). Never push to upstream. Publishing
  (a fork, a PR) is the user's call: ask first.
- **License:** upstream is **CERN-OHL-S-2.0**, which is strongly reciprocal.
  A modified design that is distributed must stay CERN-OHL-S and ship its
  sources. Code copied from leaf-gw is MIT (Stephen Bouche, the user), so it can
  go in; keep the MIT notice on copied files, and credit the upstream designer
  (Jericho Adler) in an `ATTRIBUTION.md` as leaf-gw does.
- **Push only when told.** Commit freely on the branch.
- **Every change states its test, and new checks are proven to bite:** a
  mutation of the real design must make the check fail for the intended reason,
  and the check must fail on the old design where it should.
- **Build in Nix.** Tools come from a flake dev shell, not from the host.
- **Ask the user before anything outward-facing:** ordering, publishing,
  messaging the upstream author.
- **No car testing.** Car testing is the user's decision; bench only.

## 1. What the box is (from the netlist, not the README)

`port/facts/netlist.txt` is every net of the "Final" schematic.
`port/facts/bom_from_schematic.csv` is its BOM.

It is a **passive comma-style harness box** with no MCU. It sits inline on the
camera harness: J3 is the CAR side, J4 the camera side, both JAE MX34032NF4
32-pin. A comma device plugs into J1 (USB-C) and does the man-in-the-middle in
software, as comma's stock harness boxes do.

| block | parts | what it does |
|---|---|---|
| Bypass relay | K1 Omron G5V-2-H1 DC12 (DPDT), CR1 1N4148W across the coil | Coil hard-wired across VIN/GND, so it is energized whenever the box is powered. NC (unpowered): VCU_P↔CAMERA_P (13↔11), VCU_N↔CAMERA_N (4↔6), a straight pass-through. NO (powered): the VCU lines go to VCU_P_C / VCU_N_C |
| Split switches | U1, U2 Vishay DG419 (SPDT), IN = SBU1 | SBU1 low: U1 COM (CAMERA_P) ↔ NC (VCU_P_C) and U2 COM (VCU_N_C) ↔ NC (CAMERA_N), so the bus is joined again through the switches. SBU1 high: the bus is split; camera pair terminated by R4 120 Ω (U1 NO → R4 → CAMERA_N); U2 NO is unconnected |
| comma link | J1 USB-C | A2/A3 = VCU side (VCU_P_C/N_C), B2/B3 = camera side, A10/A11 = RADAR pair, B10/B11 = "COMMA" pair (only an ESD diode on it, goes nowhere else), A8 = SBU1, B8 = SBU2, VBUS pins = VIN |
| Ignition to comma | Q1 DMN3200U, R6/R8 1k divider from IGN, R7 1k | IGN high pulls SBU2 low through R7 |
| SBU1 load | R2 + R3 (120 Ω each) SBU1 → GND | 240 Ω to ground on SBU1. Purpose unclear (the old review called R2/R3 a "1:1 gate-bias divider", but they now go nowhere but GND). **Ask / verify** |
| Power | J2 Molex 2125280400 (4-pin): pin 4 VIN, pin 3 GND; D9 SMAJ16A on VIN | the only power input. VIN also goes out on USB-C VBUS to the comma |
| Pass-through | J3.n ↔ J4.n for 2, 4, 11, 12, 13 (Harness_GND), 21/22 (RADAR), 23–32, 25 (IGN), 26 (Harness_12v) | copper only |
| ESD | D1, D2, D3, D8 PESD1CAN | one per pair (COMMA, CAMERA, VCU, RADAR) |

Board: 4 layers (In1 = GND plane; In2 typed "signal"); one GND zone on
F/B/In1. Tracks are 0.2 mm signal, 1–2 mm power. Footprints are all from a
`My_Components` library that **is not in the repo** (they live only inside the
`.kicad_pcb`). Board size: the README says 73 × 43 mm; the edge bounding box
reads 82.2 × 43.2 mm. Check whether the connectors overhang or the outline
grew.

## 2. Known problems and open questions

Treat each one as **to verify**, not a conclusion.

**Docs vs design**

- README and the recovered review describe parts that are **not in the Final
  schematic**: VBAT + VOBD inputs, two SMAJ16A, STPS2H100ZFY OR-ing diodes, a
  Phoenix terminal block J5/J6. The design has one input (J2) and one TVS.
  Decide with the user which is the intent.
- The upstream author deleted the review that listed "blockers before fab"
  (`git show 4ab80d3^:"PCB Files/design_review_2026-08-06.md"`, copied to
  `port/facts/design_review_2026-08-06.recovered.md`). Its blockers are below;
  none are fixed in the files.

**Recovered review's blockers**

1. No MPNs or LCSC numbers on 13 of 14 BOM lines (only K1 has `C128021`).
2. No fiducials. (JLC's rails carry fiducials, so this matters less if JLC
   assembles.)
3. No decoupling caps at U1/U2 supply pins.
4. No GND via at D1's ground pad.
5. In2 is a signal layer next to B.Cu with no plane between them.

**Found now (kicad-cli 10.0.8, `port/facts/drc_erc_summary.txt`)**

- **DRC:** 4 pairs of co-located (duplicate) vias, 8 silkscreen-off-edge
  findings, and 20 footprint-library mismatches (the missing library). 0
  unconnected.
- **ERC:** 83 findings: 53 missing library symbols, 20 footprint links, and 10
  pin-type warnings on K1 and CR1.

**Electrical questions, for a datasheet pass**

- **Grounds:** Harness_GND (J3/J4.13) is **not** tied to board GND, and the box
  is powered only from J2. Is the comma's ground (USB-C) the car's ground some
  other way? CAN transceivers on both sides need a common reference. Compare
  with comma's own harness boxes.
- **Fail-safe depends on power only.** If the comma crashes, hangs or is
  unplugged while the box is powered, K1 stays energized and the bus runs
  through the DG419s. SBU1 is held low by R2+R3, so the bus is joined, but
  through two analog switches, not copper. Is that acceptable on this bus? In
  leaf-gw the relay is held only by a watchdog-gated MCU output (see
  `leaf-gw/hardware/board/schematic/relay.py`, `checks/safety.py`).
- **DG419 suitability:**
  - VL and V+ are both tied to 12 V VIN. Check the logic thresholds at VL = 12 V.
  - V- = GND, so the signal range is 0..V+.
  - Check on-resistance, capacitance and bandwidth if the camera bus is
    CAN-FD (find out which Volvo/Polestar platforms and bit rates are meant:
    SPA, CMA, SPA2?).
- **Termination when split:** the camera side gets R4. What terminates the
  VCU side (which goes only to the comma)? Check panda's termination.
- **Q1 gate:** IGN / 2 reaches the gate, and IGN has no clamp. Check the
  DMN3200U VGS max against load dump.
- **Unused pair:** COMMA_P/N (J1 B10/B11) is connected to nothing but D1. Is it
  unused, or is a connection missing?
- **Interfaces to verify against primary sources:**
  - USB-C pin assignments against panda's harness definitions: `commaai/panda`,
    `board/drivers/harness.h` and its SBU usage.
  - SBU1/SBU2 semantics, including the 240 Ω load on SBU1 against how panda
    drives SBU.
  - Camera pinout: the JAE pinout and which Volvo connector this mates with.
  - Clone outside repos into `~/src/github/<owner>/<repo>`.
- **Sourcing:** JAE MX34032NF4, JAE DX07S024XJ1R1100 and the Molex 2125280400
  at LCSC/JLC (stock, Extended vs Basic); the G5V-2-H1 is THT.

## 3. What "like leaf-gw" means

leaf-gw is at `~/src/github/esc-argot/leaf-gw` (MIT). It is the user's own
project, ordered from JLCPCB as rev A on 2026-11-28. Its board is fully
generated from code, and every safety property and fab output is checked by
a test that is itself mutation-tested. Read these first:

| file | what to take from it |
|---|---|
| `hardware/board/SPEC.md` | spec format: requirements, part choices with reasons, the phases, automated checks |
| `hardware/board/README.md` | how the pipeline works; the check list and mutation table (copy the shape) |
| `hardware/board/ORDER.md` | every JLC option with its reason; the placement-preview table; cable instructions |
| `backends/panda/BRINGUP.md` | first power-on, step by step, with pass criteria |
| `HARDWARE.md` | pin tables with sources; "meter before you cut" |
| `flake.nix` | `devShells.hardware` (KiCad 10 python, kicad-cli, SKiDL, freerouting, shapely…), `devShells.enclosure`, flake `checks` |
| `hardware/board/schematic/*.py` | schematic as SKiDL code: `parts.py` (part table: symbol, footprint, LCSC, MPN), `nets.py`, one file per block, `board.py` builds the netlist |
| `hardware/board/checks/safety.py`, `bom.py`, `test_mutations.py` | netlist-level checks, e.g. the fail-safe topology (NC bypass, NO-switched termination), BOM/LCSC completeness, each with mutations |
| `hardware/board/layout/` | `placement.py` (positions as data), `routes.py` (fixed critical routes), `build.py` (place → preroute → freerouting → repair → zones → stitch → labels, retried until `validate()` passes), `fab.py` (Gerbers, JLC BOM/CPL), `render.sh` |
| `hardware/board/checks/layout.py`, `test_layout_mutations.py` | PCB-level checks (parity, pairs, planes, keepouts, copper safety, silkscreen…) and their mutations |
| `hardware/board/check.sh`, `check_layout.sh` | stage runners: no `set -e`, every stage reports, the exit code says if any failed; a missing tool **skips** and says so |
| `hardware/enclosure/` | case generated from the board (manifold3d), geometry checks with mutations, OrcaSlicer CLI profiles for ASA/ABS/PETG |

**Lessons from leaf-gw's run to JLC; each one cost a round trip:**

- **CPL frame:** JLC reads the CPL in the Gerbers' frame, which is KiCad's
  absolute coordinates with Y negated. `fab.py` writes that, and
  `check_layout.sh` compares the CPL with `kicad-cli pcb export pos`. An offset
  CPL looked fine locally and was flagged by JLC.
- **Rotations:** JLC rotations come from community tables, and some parts are
  wrong. leaf-gw's SOT-23-6 parts needed 270, not 180. Keep per-part overrides
  (`PART_CORRECTIONS`) with their source in a corrections CSV, and have the
  user check every polarized part in JLC's placement preview.
- **DRC rules:** DRC needs `.kicad_pro` and `.kicad_dru` beside the board, or
  it reports hundreds of false violations.
- **freerouting isn't deterministic:** what must reproduce is validity, not
  bytes. Build, validate (DRC plus every layout check) and retry a fixed number
  of times. Cap any search by expansions, not wall-clock time.
- **Long builds:** run them on the Steam Machine (`ssh steammachine`, 12 cores).
  Wait on a done-marker file, never on `pgrep -f` of a pattern that matches
  your own command.
- **Before an order:** do independent design-review rounds, then fix even the
  nits the user can't live with before ordering.
- **After an order:** check JLC's production-file zip against your own Gerbers
  (leaf-gw did this layer by layer).

## 4. Plan

Stop at each "Ask" and get the user's answer.

**Phase 0: decide scope (Ask).**

1. **Same function, done properly.** Keep the passive comma box. Make the
   schematic code, add checks and fab outputs, fix the blockers, and answer
   the electrical questions.
2. **leaf-gw-style active gateway.** Add an MCU, transceivers and a
   watchdog-gated relay, so a comma crash also reverts to copper. That makes it
   a new design that reuses leaf-gw's blocks. It's much bigger.
3. **Something in between,** for example a watchdog that drops K1 when the
   comma's heartbeat on SBU stops.

Also ask: which Volvo/Polestar platforms, does the user own one (test target
or not), and is the goal to order boards or to upstream improvements to
Jericho?

**Phase 1: facts (no design changes).**

- **Datasheets:** fetch them for every part. Keep them out of git; leaf-gw
  keeps PDFs local only.
- **Answer section 2's questions** with sources.
- **Pin tables:** write `HARDWARE.md`-style tables for J1, J3/J4 and J2, each
  with its source.
- **Footprints:** extract the embedded footprints from the `.kicad_pcb` into a
  repo `.pretty` library, so the design is self-contained. That clears the 20
  footprint findings.
- **Exit:** a `SPEC.md` the user approves.

**Phase 2: schematic as code.**

- **Rebuild the netlist in SKiDL** (leaf-gw layout: `parts.py` with LCSC/MPN
  per part, one file per block).
- **Netlist equivalence test:** prove the generated netlist equals the upstream
  `netlist.txt`, minus the changes you intend, and list those changes.
- **Safety checks with mutations:**
  - NC contacts join CAMERA↔VCU on both lines;
  - nothing else bridges the two sides;
  - with SBU1 low, the switches re-join the bus;
  - termination appears only when split;
  - every BOM line has an LCSC number.
- **Exit:** `check.sh` is green and every mutation is caught.

**Phase 3: layout as code.**

- **Placement and routes:** start from upstream placement (export positions
  into `placement.py`), then fix the blockers:
  - U1/U2 decoupling;
  - D1's GND via;
  - the stackup decision for In2;
  - the duplicate vias;
  - silkscreen inside the edges.
- **Layout checks:** port the relevant leaf-gw layout checks (parity, pairs,
  copper safety for the bypass, keepouts at the connectors, silkscreen), each
  with mutations.
- **Fab outputs:** `fab.py` plus a CPL frame check.
- **Exit:** a fresh `--rebuild` is valid, and so is the committed board.

**Phase 4: enclosure.**

- Either rebuild the case from the board, as leaf-gw does, or check upstream's
  `Top.3mf`/`Bottom.3mf` against the new board.

**Phase 5: order docs.**

- `ORDER.md` covering every JLC option;
- a placement-preview table;
- a bring-up doc with bench-only pass criteria.
- **Ask** before anything is uploaded.

## 5. Files here

- `port/facts/netlist.txt`: every net of the upstream Final schematic.
- `port/facts/bom_from_schematic.csv`: its grouped BOM.
- `port/facts/drc_erc_summary.txt`: upstream DRC/ERC counts and the
  non-library findings.
- `port/facts/design_review_2026-08-06.recovered.md`: the deleted upstream
  review (an automated KiCad-analysis run plus hand checks; the K1 pin
  verification in it is datasheet-backed).

**Regenerate the facts** with the leaf-gw hardware shell:

```bash
cd ~/src/github/jericho-adler/volvo-polestar-passthrough-harness-box
nix develop ~/src/github/esc-argot/leaf-gw#hardware --command bash -c '
  kicad-cli sch export netlist -o /tmp/net.net "PCB Files/Passthrough_HarnessBox_Final.kicad_sch"
  kicad-cli pcb drc --severity-all --format json -o /tmp/drc.json "PCB Files/Passthrough_HarnessBox_Final.kicad_pcb"
  kicad-cli sch erc --severity-all --format json -o /tmp/erc.json "PCB Files/Passthrough_HarnessBox_Final.kicad_sch"'
```

## 6. Decisions (2026-11-28)

- **Scope: option 1**, same function done properly. Passive comma box, no MCU,
  no watchdog.
- **Platform: CMA** (XC40 / C40 / Polestar 2).
- **Goal: order boards for the user's own car.** Bench first; car testing is
  the user's call.
- **Power input: single J2, as in the Final schematic** (left to Claude's
  discretion). The Final schematic is the newest artifact and the board matches
  it; the dual VBAT/VOBD + STPS2H100ZFY + Phoenix J5/J6 text in the README and
  the old review is stale. Fix the README; revisit only if Phase 1 finds a
  reason the box needs a second source.
  **Reversed at Phase 1 exit:** Phase 1 found that comma's harness box also feeds VIN
  from harness 12 V and IGN through STPS2H100ZFY, so the user accepted SPEC P3.
  **Restored the same day:** the VIDA pinout showed the 32-pin connector is
  VCU1 4/338.EB. Pin 26 is the VCU's own +30 feed and pin 13 is a sensor-ground
  output, so P2 and P3 were withdrawn and J2 is again the only power and ground.
