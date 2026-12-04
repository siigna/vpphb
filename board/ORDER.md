# Ordering the board (JLCPCB)

Everything JLCPCB needs is generated in `out/fab/` by `layout/fab.py` and
checked by `check_layout.sh`. Only order from a commit where
`nix flake check` passes. Shape from leaf-gw's ORDER.md.

After any schematic or board change, regenerate and recheck the outputs from the
repo root:
- `nix develop .#hardware --command ./board/check.sh --update` (netlist, BOM)
- `nix develop .#hardware --command ./board/check_layout.sh --update` (Gerbers,
  BOM, CPL)
- `nix develop .#hardware --command ./board/layout/render.sh` (the colour
  previews; no check compares them with the board)

> Bench first; car testing is your call (see `../SPEC.md`). Status
> (2026-11-29): 10 × MX34032NF4 ordered into JLC's private parts library; the
> board order itself is in progress.

## Files

| upload step | file |
|---|---|
| PCB (Gerber) | `out/fab/harness_box-gerbers.zip` |
| Assembly: BOM | `out/fab/harness_box-bom.csv` |
| Assembly: pick and place (CPL) | `out/fab/harness_box-cpl.csv` |

`out/fab/harness_box-cpl-corrections.csv` records what `fab.py` changed in
each part's rotation and position, and where each number came from. It is
for checking, not for upload.

## PCB options

| option | choose | why |
|---|---|---|
| Base material | FR-4, TG155 if offered | margin for a hot cabin |
| Layers | 4 | F.Cu / In1 GND plane / In2 GND pour + power / B.Cu |
| Dimensions | 82.0 × 43.0 mm (JLC reads it from the Gerbers) | the outline's centreline. KiCad reports 82.2 × 43.2, which includes the 0.2 mm outline line (the README's figure) |
| PCB qty | 5 | bring-up and spares |
| Thickness | **1.6 mm** | the case clamps 1.65 mm between its seat and the lid's bosses (`checks/enclosure.py`) |
| Specify stackup (impedance) | no | upstream's traces (0.2 mm) weren't drawn for a stackup; CAN at 500 kbit/s doesn't need one. FlexRay (pins 27–30, 10 Mbit/s) only passes through: see "Risks" |
| Impedance control | no requirement | as above |
| Solder mask / silkscreen | any; previews of every JLC colour in `out/render/colors/` | ENIG previews for each; green also as HASL |
| Surface finish | **ENIG** | J1 (USB-C, 0.5 mm pitch) wants a flat pad; HASL can bridge or leave it uneven |
| Outer / inner copper | 1 oz / **1 oz** | VIN to the comma (up to ~1.5 A) runs on In2. Its trunk narrows to 0.7 mm for 6 mm (a CAMERA_P via) and 0.4–0.5 mm at J1's VBUS fan-out: about 25–30 °C rise at 1.5 A on 0.5 oz, roughly half that on 1 oz (IPC-2152 estimate, review round 2) |
| Via covering | **Plugged** (JLC often no longer offers "Tented" for 4-layer) | the Gerbers draw every via covered by mask; plugged matches that. Not filled-and-capped (that's for via-in-pad; this board has none, `check_return_vias`), and not untented. Vias are 0.3 / 0.6 mm (the standard option) |
| Min via hole size / diameter | **0.3 mm** (e.g. "0.3mm/(0.4/0.45mm)", no extra cost) | all 116 vias are 0.3 mm drill / 0.6 mm pad, none smaller; the smaller options cost extra for nothing. (J1's 0.45 mm holes are component holes, not vias) |
| Min track / spacing | standard | narrowest track 0.187 mm, clearance setting 0.14 mm, both inside JLC's 4-layer minimums |
| Board outline tolerance | ±0.2 mm (regular) | the case leaves 0.4–0.9 mm round the board |
| Panel / rails | JLC's choice | the board is under JLC's 70 mm assembly-panel minimum, so JLC adds rails on the top and bottom edges with V-cuts (batch 1). Copper stays ≥ 0.5 mm from every board edge (`min_copper_edge_clearance`), above JLC's 0.4 mm V-cut rule. A V-cut edge is ±0.4 mm: file it if it binds in the case |
| Mark on PCB (order number) | remove it (option fee), or let JLC place it | "specify a location" needs a `JLCJLCJLCJLC` text on the board, which it doesn't have |
| Confirm production file | **yes** | approve JLC's processed files: catches a misread layer. JLC may ask to drill J1's twelve 0.45 mm holes (B1–B12) at 0.50 mm: its capabilities page recommends plated holes ≥ 0.5 mm. **Accept it.** Checked 2026-11-30: the pins are 0.15 × 0.12 mm (≤ 0.20 × 0.15, about 0.25 mm across; JAE SJ116123), so even JLC's −0.08 mm hole tolerance leaves room. 0.50 mm is exactly IPC-2222's Level A minimum (max lead + 0.25 mm; 0.45 is Level B), the most generous fit, and Xile's JLC boards worked at 0.50. Known and accepted: the ring is 0.10 mm (0.075 mm at 0.50) against JLC's 0.15 mm multilayer minimum, and the holes are 0.35 mm apart edge to edge (0.30 at 0.50) against JLC's 0.45 mm pad-hole spacing (JLC doesn't say whether that is edge or centre; centres are 0.8 mm apart, and Xile's order wasn't flagged for it). The 0.8 mm pitch and JAE's Ø0.65 lands leave no room to change either. The full electrical test catches a broken-out ring |
| Electrical test | flying probe, full | |
| Gold fingers, castellated, edge plating, etc. | no | not used |

## Assembly options

| option | choose | why |
|---|---|---|
| PCBA type | Standard | J1–J4 and K1 are through-hole (J1 hybrid); Economic doesn't place them |
| Assembly side | top | every part is on the top |
| PCBA qty | 2 to start, or 5 | |
| Edge rails / fiducials | added by JLCPCB | the board has none of its own (review blocker 2, deliberately left to JLC) |
| Depanel boards and edge rails | **yes** | leftover tabs can keep the board out of the case |
| Confirm parts placement | **yes** | check the table below in JLC's preview |
| Parts selection | by customer | every BOM line has an LCSC number |
| Conformal coating | no | |
| Through-hole parts | assembled by JLCPCB | or leave J1–J4/K1 off and hand-solder them (32 + 32 + 16 + 4 + 8 pins) |

### At the BOM step

- **J3, J4 (JAE MX34032NF4, C5359473):** JLC stocks only 2, and each board needs
  2.
  - **Status:** 10 were ordered into the private parts library (2026-11-29),
    enough for all 5 boards. When they arrive, set the J3/J4 line at the BOM
    step to use your own parts.
  - **Why it matters:** the BOM step won't proceed with a shortfall.
  - **For a later order:** buy the shortfall into the private library first
    (JLCPCB Parts → Parts Manager / global sourcing). Otherwise, choose "do not
    place" and hand-solder, or order PCBA qty 1 using JLC's stock.
- **CR1:** C81598 (Semtech 1N4148W, Basic). The original C83528 read 0 in
  JLC's assembly stock.
- **D10:** C21565 (CJ BAV21W, 200 V) and **Q2:** C78962 (Nexperia BSS123, 100 V),
  both Extended, since the datasheet check (2026-11-29).
- **J2 (Molex 212528-0400, C5354889):** 20 in stock.
- Everything else was well stocked on 2026-11-28 (`out/parts.csv`).
- If a part is out of stock, stop and swap it in `schematic/parts.py`. Don't
  let JLC substitute.

### At the placement preview (and the placement confirmation)

These rotations come from package rules, not from each part's own JLC
footprint. Every polarized part needs its mark checked:

| ref | part | rotation added | check in the preview |
|---|---|---|---|
| U1, U2 | DG419LE, SOIC-8 | 270 | pin-1 dot on pad 1: right column (K1 side), bottom end |
| Q1 | DMN3200U, SOT-23 | 180 | single lead (drain, pin 3) on our pad 3 |
| D1–D3, D8 | PESD1CAN, SOT-23 | 180 | single lead (pin 3, GND) on our pad 3 |
| D9 | SMAJ16A, SMA | 0 | cathode band on the left pad (pad 1, VIN); the footprint now draws one (upstream's had no mark) |
| CR1 | 1N4148W, SOD-123 | 0 | cathode band on the top pad (pad 1, COIL_P, level with K1.16) |
| D6 | BZT52C13, SOD-123 (C21570, Extended) | 0 | cathode band on the bottom pad (pad 1, VSW, toward C1) |
| D7 | BZT52C5V6, SOD-123 | 0 | cathode band on the top pad (pad 1, Q1 gate) |
| J1 | USB-C DX07 | 0, offset to the plated pins' box centre (pegs left out) | body over its pads, opening at the board edge |
| J2 | Molex 212528-0400 | 0, offset to the plated pins' box centre (pegs left out) | latch side as the silkscreen outline |
| J3, J4 | MX34032NF4 | 0, offset to the plated pins' box centre (pegs left out) | mating face over the board edge, pegs in their holes |
| K1 | G5V-2-H1 | 0, offset to the pads' box centre | pin-1 mark on our pad 1 |
| Q2 | BSS123, SOT-23 | 180 | single lead (drain, pin 3) on our pad 3 |
| Q3, Q4 | 2N7002, SOT-23 | 180 | single lead (drain, pin 3) on our pad 3 |
| D10 | BAV21W, SOD-123 | 0 | cathode band on pad 1 (COIL_P) |

C1, C2 and the resistors are unpolarized. When a part is wrong, ask JLC to
correct it in the confirmation. Then add the fix to `layout/fab.py`
CORRECTIONS with its source, so the next order gets it right.

## The pigtail (J3 ↔ VCU1)

This is not from JLC. It's a plug-to-plug cable, pin n to pin n (SPEC.md
"Pigtail"). BOM per cable:

- 2 × JAE MX34032SF4
- 38 × M34S75C4F2 crimps
- 19 wires, all 0.5 mm² (M34S75C4F2 takes 0.5–0.75 mm²); no cavity plugs (the series has none)

The used positions are 2, 4, 11–13 and 19–32 (19 of the 32). Crimp to the cavity numbers on
JAE's SF4 drawing (SJ114408). Keep the cable short, and twist 19/20, 21/22,
23/24, 27/28 and 29/30 as pairs. A cable supplier builds it from `PIGTAIL.md`, which
is self-contained: send that file, with the length filled in.

## Other cables

- **J2:** comma power from the OBD-II port. J2 is the Micro-Fit+ 212528-0400
  that comma's own harness box uses for comma power; the pinout is verified
  against Molex's drawing (SPEC.md O2).
- **J1:** the comma device's USB-C harness cable.

## After the order

Compare JLC's production files (the zip they return for confirmation) with
`out/fab/gerbers/`, layer by layer. This was leaf-gw's lesson: it catches a
misread layer, or a mark left on.

## Risks to know before paying

- **FlexRay (27–30) is not impedance-controlled.** It passes through the
  pigtail, J3, about 60 mm of upstream's board traces and J4. Bench-test it
  or check it in the car before relying on it.
- **CPL rotations are unverified.** The table above is the check.
- **The case:** print `3D models/Case/Top_relief.3mf` (not `Top.3mf`, whose boss sits on D9's pad) with `Top.3mf`'s print settings, and the tray `Bottom.3mf` as is.
