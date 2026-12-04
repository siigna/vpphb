# Volvo/Polestar CMA harness box: spec

**Status: approved 2026-11-28 (Phase 1 exit). Revised through 2026-11-29:** the
VCU1 pinout withdrew P2/P3; design reviews 1 and 2 added P12–P15. "Proposed
changes", "Design review, round 1/2" and "Open questions" carry the record.
Items marked **Open** still need a fact we don't have yet.

A passive comma-style harness box for Volvo CMA cars (XC40 / C40 / Polestar 2).
It sits inline on the **VCU1 connector 4/338.EB** (Vehicle Computational Unit
1) and intercepts Mid 1 CAN (pins 19/20). A comma device on the USB-C port does
the man-in-the-middle in software. The box has no MCU.

```text
VCU1 ◀──pigtail (32-pin plug ↔ plug)──J3 [ box ] J4◀── car harness plug 4/338.EB
                                         │    │
                         comma ◀── J1 USB-C    J2 Molex 4-pin ◀── comma power (OBD): 12 V, GND, CAN3
```

The box needs three cables: the pigtail to the VCU (see "Pigtail"), comma power
on J2 (the box's **only** power and ground; the VCU connector has no chassis
ground), and the comma's USB-C cable.

The box is derived from comma's open harness box
([`harness/v3/Harness_Box.pdf`](https://github.com/commaai/hardware/blob/master/harness/v3/Harness_Box.pdf),
cited below as **HB**). Its switch, SBU and ignition circuits match HB part for
part. What this box adds is K1, a mechanical relay that gives a copper bypass
when the ignition is off or the box is unpowered (P11).

> Bench only until the user decides otherwise. The camera bus carries the
> lane-keeping path. The K1 bypass is the only fail-safe, and it covers power
> loss or ignition off only, not a comma crash (see Requirement 1).

## Requirements

1. **Ignition off or unpowered = stock.** With IGN low (K1's coil is on IGN
   through D10 and Q2, P11/P12), K1's NC contacts join the VCU and car-harness
   lines in copper, no termination is switched in (P14), and every other pin
   passes straight through. *Limit (accepted in Phase 0, option 1):* if the
   comma hangs while the ignition is on, the bus stays as the comma left it:
   joined through U1/U2 if SBU1 was low, split if it was high. It is not copper
   until the ignition goes off. P14 has a further limit at low +15.
2. **comma-compatible.** J1's pinout, SBU loads and ignition signalling follow
   comma's OBD-C convention, so stock panda firmware works unmodified.
3. **No car modification.** J4 takes the car's VCU1 harness plug; J3 reaches the
   VCU header through the pigtail. Nothing is cut or spliced.
6. **Don't load the VCU's feeds.** Pins 25 (+15) and 26 (+30) are the VCU's own
   0.35 mm² fused supplies (VIDA). The box may sense +15 and hold K1 from it
   (about 20 mA in total), but the comma is powered only from J2.
4. **Assembled by JLCPCB.** Every part has an LCSC number, and JLC also
   assembles the through-hole parts (J1–J4, K1; decided 2026-11-28). J3/J4 come
   through JLC global sourcing.
5. **Checked.** ERC, DRC, the netlist safety checks and the fab outputs run from
   one script in the Nix shell, and each check is mutation-tested (Phase 2/3).

## Connectors

### J1 USB-C (JAE DX07S024XJ1R1100) to the comma

Source: comma [`OBD-C.sch.pdf`](https://github.com/commaai/hardware/blob/master/harness/OBD-C.sch.pdf)
and HB for the bus assignment; the JAE drawing (LCSC copy, matches the footprint)
for pin positions.

| pin | comma name | this box's net | goes to |
|---|---|---|---|
| A2 / A3 | CAN0_H / L (comma calls it "car"; here **the VCU side**, O11) | VCU_P_C / VCU_N_C | K1 NO (9 / 8), U1 NC / U2 COM |
| B2 / B3 | CAN2_H / L (comma calls it "camera"; here **the car harness**, O11) | CAMERA_P / CAMERA_N | J4.20 / 19, K1 NC, U1 COM / U2 NC |
| A11 / A10 | CAN1_H / L (radar) | RADAR_P / RADAR_N | J3/J4.22 / 21 pass-through |
| B11 / B10 | CAN3_H / L (comma power) | COMMA_P / COMMA_N | J2.2 / J2.1 (P1) |
| A8 | SBU1 (relay) | SBU 1 | 240 Ω to GND (R2 + R3); through R11 to U1/U2 IN, which Q3 holds low with the ignition off (P14) |
| B8 | SBU2 (ignition) | SBU 2 | R7 1 kΩ → Q1 drain |
| A4 A9 B4 B9 | VIN | VIN | 12 V to the comma |
| A1 A12 B1 B12, S1–S4 | GND | GND | S2–S4 added by P8 |

When the cable is flipped, panda swaps buses 0 and 2 in software
(`panda/board/drivers/can_common.h:131-136`). The harness side doesn't change.

### J3 (VCU side) and J4 (car harness side): JAE MX34032NF4

Pin functions: Volvo VIDA wiring data for **4/338.EB, Vehicle Computational
Unit 1 (VCU1)**, with a front-view pinout ("Volvo-style", numbered as the
table). Both come from Paper's reference design (paper5590/openpilot; posted in
a Discord thread, forwarded by the user 2026-11-28). This resolves O1.
Footprint: JAE drawing SJ114407 (2.2 mm pitch, 1.1 mm row offset, pegs all
match). Upstream named 19/20 "VCU" on J3 and "CAMERA" on J4. The names are kept
in the code, but J4's side is the car harness (Mid 1 CAN), not a camera.

| pin | signal (VIDA; Volvo network schematics where they differ: the XC40 and Polestar MY24 sets agree) | wire | on the box |
|---|---|---|---|
| 2, 4 | LIN | 0.35 VT/WH, GN | copper |
| 11 / 12 / 13 | headlamp levelling sensor (7/118): 5 V supply (P5V0_LEVELLING) / signal (SIG_LEVEL_FRONT) / **signal ground (GND_SIG_LEVEL_FRONT)**, all outputs | 0.5 | copper only; **13 is not chassis ground** |
| 19 / 20 | Mid 1 CAN L / H | 0.35 BN/GN, BN/WH | **intercepted:** K1 / U1-U2 |
| 21 / 22 | Front 1 CAN L / H | 0.35 | copper, plus comma CAN1 (J1 A10/A11) |
| 23 / 24 | **Front 3 CAN L / H** (CAN_1_L / CAN_1_H; VIDA labels 23 "Chassis CAN H" and 24 "Front 3 CAN H") | 0.35 GN/YE, WH/GN | copper; a pair, twist it in the pigtail |
| 25 | +15 (ignition relay, KL15), in | 0.35 BU/GN | copper, plus K1 coil and the R6/R8 → Q1 sense |
| 26 | +30 battery feed (KL30B, fuse EF23), in | 0.35 RD | copper only |
| 27 / 28, 29 / 30 | FlexRay BP / BM (two networks: 27/28 Front 2, point to point to BCM2 4/17, the brake module; 29/30 the Backbone, a daisy chain ASDM … CEM → VCU1, terminated at the ASDM and VCU1) | 0.35 GN, WH | copper: route as pairs (Phase 3). See `research/flexray/NOTES.md` |
| 31 / 32 | coolant level sensor (expansion tank 7/276): return (RETURN_SIG_COOLANT_LEVEL) / signal (SIG_COOLANT_LEVEL); VIDA calls them sensor supply / ground | 0.35 | copper |
| 1, 3, 5–10, 14–18 | (not in the VIDA table) | | not connected |

The VIDA table gives only the H line for pins 23 and 24.

**O8 resolved:** the footprint matches JAE SJ114407's PCB layout, which is a
component-side view. Its front view and its layout both put pin 1 on the right
of the row farther from the board edge. The checked points:
- 2.2 mm pitch, pin 1 → 16 = 33 mm.
- Row 17–32 is 3.5 mm nearer the edge and offset 1.1 mm.
- Ø3.2 pegs 35.1 mm apart, 9.3 mm from row 1, 0.5 mm outside the end pins.

Plug-to-header mating is keyed, so plug pin n always meets header pin n. The
pigtail is therefore wired pin n to pin n, with each plug crimped to the cavity
numbers on JAE's MX34032SF4 drawing (SJ114408). Paper's front view (pin 1
top-left) is the plug face, the mirror of the header face (pin 1 top-right).

### Pigtail (J3 ↔ VCU1)

J3 is a header and so is the VCU's connector, so they need a plug-to-plug
cable, wired pin n to pin n. Paper's T-harness BOM (wiki "T-Harness Creation
(Red Panda)") uses an MX34032SF4 plug on the VCU and M34S75C4F2 crimps, which
suggests this BOM per cable (inferred, verify against the JAE drawings):

| qty | part |
|---|---|
| 2 | JAE MX34032SF4 (plug) |
| 38 | JAE M34S75C4F2 crimp (19 positions × 2 ends) |
| 19 | wire: all 0.5 mm² (M34S75C4F2 takes 0.5–0.75 mm²), as short as the mounting allows. No cavity plugs (the non-waterproof series has none) |

The used positions are 2, 4, 11–13 and 19–32: 19 of the 32. Upstream's
community found this cable hard to build; one builder had a cable supplier make
5. **O9 resolved:** a cable supplier builds it from `board/PIGTAIL.md`. FlexRay
(27–30) runs through the pigtail and the box, so keep it short and keep the
pairs twisted.

### J2: Molex 212528-0400 (4-pin)

HB uses the same part for comma power: pin 1 CAN3_L, pin 2 CAN3_H, pin 3 GND,
pin 4 VIN. With P1 this box uses all four. J2 is the box's only power and
ground. **O2 resolved (2026-11-29):** Molex's sales drawing (2125280000 rev C1,
"PCB layout: 4 ckt header", component side) puts circuits 1 (right) and 2
(left) on the row nearer the Ø3.00 peg, 3 above 1 and 4 above 2. The peg sits
1.50 mm in from the left column and 4.30 mm past the 1–2 row. The footprint
matches pad for pad, and `bom.check_footprint_geometry` now checks it. The
drawing and Molex's STEP (which also places the tails on these pads) are kept
outside git, in `~/src/datasheets/volvo-harness-box/`. **O3:** comma power, from the OBD
port.

## Blocks

### Bypass relay K1: Omron G5V-2-H1 DC12

Datasheet K046-E1-06 p2/p4.
- **Coil:** 960 Ω, 12.5 mA, about 150 mW. Must-operate 9 V, must-release
  0.6 V, max 21.6 V.
- **Contacts:** 1 A at 24 VDC.
- **Ambient:** −25 to 70 °C operating. A parked cabin in sun can pass 70 °C; K1 is then out of rating (it only has to hold or release, not switch load).
- **Pinout:** coil 1–16, COM 4/13, NC 6/11, NO 8/9. It matches the netlist.
- **Coil supply:** +15 (pin 25) through D10, returning through Q2, which is
  gated by VIN/2 (P11, P12). So ignition off, or comma power off, means copper.
- **CR1:** across the coil, cathode to coil+. `bom.check_footprint_geometry`
  checks the footprint's band is on pad 1.

### Split switches U1/U2: Vishay DG419LE (DG419LEDY-T1-GE4)

Same part as HB. Datasheet Vishay 76432 Rev D.
- **Supply:** V+ = VL = VSW (VIN through R1, clamped by D6, P5), V− = GND. The part is rated 3–16 V; abs max for V+
  and VL is 18 V.
- **Switch:** Ron 11 Ω typ, 18 Ω max over temperature. Con 20 pF, Coff 6 pF.
  Bandwidth is not specified.
- **Logic:** at VL = V+ = 12 V the threshold is about 2.6 V (typical curve
  only). The VINH/VINL limits are guaranteed only at VL = 5 V.
- **SBU1 polarity:** comma's doc says SBU1 is driven to 5 V to split. Panda
  firmware drives the relay pin open-drain, active low
  (`harness.h:28-35, 143-146`), which implies a high-side switch on the comma
  device. That circuit isn't public. **Open O4 (bench):** measure SBU1 with
  intercept on and off.
- **Problem: supply abs max.** D9 clamps at up to 26 V (SMAJ16A at 15.4 A),
  above the 18 V abs max. HB has the same exposure (SMF16A). See **P5**.
- **Problem: negative common mode.** CAN allows −2 V common mode. Signal pins
  are rated −0.3 V to V+ + 0.3 V, so they conduct into the body diodes below
  GND. This is accepted as in HB. The box's ground is the OBD ground (through
  comma power), and the VCU is grounded to the same chassis.

### Ignition to SBU2: Q1 DMN3200U, R6/R8 47k/47k (P13), R7 1k

Same circuit as HB: ignition pulls SBU2 low through 1 kΩ.
- **Problem:** Q1's VGS max is ±8 V. The gate sees IGN/2, which is 7.2 V at
  14.4 V and 8 V at 16 V. IGN is not behind D9. See **P4**.

### Power: J2 → VIN, D9 SMAJ16A

- **D9:** standoff 16 V, VBR 17.8–19.7 V. Fine at 14.4 V.
- **Load dump:** not rated against an unsuppressed load dump. Modern cars
  suppress centrally (unverified for CMA).
- **VIN feeds:** U1/U2 (through R1/D6), the comma's VBUS, and the Q2/Q3 gate
  dividers (R9/R10, R12/R13; about 0.26 mA).
- **Not on VIN:** +15 (K1's coil, the Q1 sense) and +30 (copper only) are not
  behind D9.

### ESD: D1, D2, D3, D8 PESD1CAN

VRWM 24 V, Cd 11 pF typ / 17 pF max per line. OK.

## Proposed changes

| # | change | why | source |
|---|---|---|---|
| P1 | Connect COMMA_P/N (J1 B11/B10) to J2 pin 2 / pin 1 | HB does this. Today the pair dead-ends at D1 | HB |
| ~~P2~~ | **Withdrawn:** tie J3/J4.13 to board GND | VIDA: pin 13 is the VCU's sensor-ground *output* to 7/118, not chassis. Tying it would push the comma's return current into the VCU | VIDA 4/338.EB |
| ~~P3~~ | **Withdrawn:** OR +30 / +15 into VIN | VIDA: 26 is the VCU's own +30 through fuse EF23 and 25 is +15, both 0.35 mm². The comma's 1–2 A there could blow the VCU's fuse. Upstream's J2-only power was right; the Phase 0 "single J2" call stands | VIDA 4/338.EB |
| P4 | Clamp Q1's gate, e.g. a 5.6 V zener gate→GND, or retune R6/R8 | VGS ±8 V is reached at IGN = 16 V | DMN3200U DS31188 p2 |
| P5 | **Accepted: series R + zener (about 15 V)** on V+/VL only, keeping the DG419LE. Rejected: the classic DG419 (Ron 40 Ω) and leaving it as-is | D9's clamp of 26 V is above the 18 V abs max | Vishay 76432 p2, Littelfuse SMAJ p2 |
| P6 | 100 nF at each DG419 V+/VL | Review blocker 3 | recovered review |
| P7 | **Accepted:** add VCU-side termination when split (U2 NO → 120 Ω → VCU_P_C), as HB's optional R6 | Without it, the comma's side is unterminated when split | HB |
| P8 | Put USB-C shell pads S2–S4 on GND | Only S1 is on GND now | DX07 footprint |
| P9 | Fill MPN/LCSC on every BOM line (table below) | Review blocker 1 | |
| P10 | **Done:** README describes the built design | It described parts that aren't there | |
| P11 | **Accepted (Claude's call, delegated 2026-11-28):** K1's coil and CR1 move from VIN to IGN (+15) | Comma power on J2 is likely always on, so a coil on VIN would stay energized while parked (12.5 mA, about 0.3 Ah/day), and the bus would be copper only with the box unplugged. On +15, ignition off means copper. This is leaf-gw's rule, and it still holds after P3 was withdrawn. The coil sees raw +15 (not behind D9). Its 180 % maximum (21.6 V) is not a continuous rating and derates with temperature; 16 V running is 127 %, which is fine | K046-E1-06 p2, VIDA |
| P12 | **Accepted (review round 1):** D10 in series from +15 to coil+; coil− returns through Q2 (BSS123; 100 V, and D10 is a 200 V BAV21W: both sit on raw +15 and its transients), gated by VIN/2 (R9/R10); CR1 across the coil only | J2 is the box's only ground. With J2 off and +15 on, the coil's 12.5 mA had no way home except out through the DG419LE clamp diodes into the CAN lines. Now only R6/R8's ≤ 0.17 mA (16 V / 94 kΩ) does (round 2). CR1 also sat straight across the VCU's +15; now a shorted CR1 loads +15 only through D10 and Q2, with J2 on (a double fault) | review rounds 1–2; Vishay 76432 p2 |
| P13 | **Accepted:** R6/R8 47k/47k | 0.13 mA from +15 instead of 6 mA (DMN3200U VGS(th) ≤ 1.0 V) | DS31188 p2 |
| P14 | **Accepted:** U1/U2 IN = SBU1 through R11 (10k), held low by Q3 (gate VIN/2, R12/R13) unless +15 turns Q4 on (gate on Q1's clamped IGN/2) | Ignition off released K1, but a comma still holding SBU1 high would have switched R4 onto the stock bus (three 120 Ω, about 40 Ω). **Limit (round 2, accepted):** IN follows +15, not K1's actual state. With +15 on but too low for K1 to pick up, a third terminator can still appear while the comma splits. That is +15 < 10 V cold or < 11 V hot (D10 + Q2 drop about 1 V, must-operate 9 V); cranking dropout is the same case. Only ICE CMA cars crank; the Polestar 2 doesn't. Fixing it would need a contact on a third relay pole | review |
| P15 | **Accepted:** D6 BZT52C13 (12.4–14.1 V) | BZT52C16's 17.1 V max, plus its dynamic resistance and drift, reached the DG419LE's 18 V abs max | review; BZT52 tables |
| — | D1 GND via, duplicate vias, silk off-edge, In2 stackup, fiducials | Layout blockers: Phase 3 | DRC, review |

## BOM / LCSC (queried 2026-11-28)

| ref | MPN | LCSC | type | stock |
|---|---|---|---|---|
| U1, U2 | DG419LEDY-T1-GE4 | C2673265 | Ext | 1958 |
| Q1 | DMN3200U-7 | C461018 | Ext | 8770 |
| D9 | SMAJ16A (Littelfuse) | C74561 | Ext | 13748 |
| K1 | G5V-2-H1 DC12 | C128021 | Ext | 10967 |
| D1–D3, D8 | PESD1CAN,215 | C15771 | Ext | 94071 |
| CR1 | 1N4148W (Semtech) | C81598 | Basic | 4084401 (C83528, Diodes' -7-F, read 0 in JLC's assembly stock) |
| J3, J4 | MX34032NF4 | C5359473 | Ext | **2** (2 per board) |
| J1 | DX07S024XJ1R1100 | C134113 | Ext | 778 |
| J2 | 212528-0400 | C5354889 | Ext | **20** |
| R2–R4 | ESR03EZPJ121 (0603) | C2846664 | Ext | 67786 |
| R1 (P5), R7 | ESR03EZPJ102 1k (0603) | C253329 | Ext | 156463 |
| R5 (P7) | ESR03EZPJ121 | C2846664 | Ext | same line as R2–R4 |
| R6, R8 (P13), R9, R10 (P12), R12, R13 (P14) | 0603WAF4702T5E 47k | C25819 | Basic | 4465217 |
| R11 (P14) | 0603WAF1002T5E 10k | C25804 | Basic | 38740498 |
| Q2 (P12) | BSS123,215 (Nexperia; 100 V, VGS ±20 V) | C78962 | Ext | 182126 |
| Q3, Q4 (P14) | 2N7002 (CJ; VGS ±20 V, VGS(th) 1.0–2.5 V) | C8545 | Basic | 5594113 |
| D10 (P12) | BAV21W (CJ; 200 V) | C21565 | Ext | 83985 |
| D6 (P15) | BZT52C13 (12.4–14.1 V) | C21570 | Ext | 6208 |
| D7 (P4) | BZT52C5V6 | C2119 | Ext | 28861 |
| C1, C2 (P6) | CC0603KRX7R9BB104 100 nF 50 V | C14663 | Basic | 43475251 |

P5's 1 kΩ drops < 0.1 V at the
DG419LE's ≤ 10 µA static supply current (Vishay 76432 p3).

**O5 decided:** J3/J4 stock covers one board, so they will come through JLC
global sourcing. SBU1's 240 Ω at 5 V
dissipates 52 mW per resistor, within the ESR03's 250 mW.

## Open questions

- **O1:** resolved: VCU1 4/338.EB (VIDA).
- **O2:** resolved: J2's footprint matches Molex's drawing (see "J2").
- **O3:** resolved: comma power (OBD) on J2, mandatory.
- **O4:** SBU1 voltage from the comma, intercept on and off (bench).
- **O5:** resolved: JLC global sourcing.
- **O6:** Mid 1 CAN bit rate, and CAN or CAN-FD. Upstream opendbc has no
  CMA port; one fork claims CMA support (`cschmittiey/openpilot`, unchecked).
  This decides whether the DG419LE's 20 pF / 11 Ω is fine. 500 kbit/s is
  expected to be fine; FD needs a bench test.
- **O7 (car, your call):** whether R4 is right. When split, R4 terminates J4's
  side (the car harness) and R5 the comma's VCU side. R4 is only right if the
  VCU was an end node of Mid 1. VIDA shows Mid 1 going to 94/322, a splice; if
  the VCU isn't an end, splitting leaves about 40 Ω on the car side. Measure
  J4 19 ↔ 20 on the car's plug with the VCU unplugged: 120 Ω means R4 is
  right, 60 Ω means remove R4. (Correction, review round 1: this item used to
  say J4's side had no termination.)
- **O11 (software):** the USB-C bus mapping is upstream's, which is the reverse
  of comma's convention. The VCU (the module openpilot replaces) is on A2/A3
  (comma's CAN0, "car"), and the car harness is on B2/B3 (CAN2). Decision
  (2026-11-29): keep upstream's mapping and document it for the opendbc /
  panda-safety port, which must use VCU = bus 0 and car = bus 2.
  Paper's port (`paper5590/opendbc` `master-cma`, `safety/modes/volvo.h`)
  uses exactly that: bus 0 = VCU1 side, 1 = PT (Front 1), 2 = PSCM side.
- **O8:** resolved: the footprint matches SJ114407; the pigtail is pin n to n.
- **O9:** resolved: a cable supplier, from `board/PIGTAIL.md` (the length is yours to measure in the car).
- **O10:** resolved: the lid boss is relieved over D9 (`Top_relief.3mf`).
- **O12 (future, unconfirmed):** a ground that isn't comma power's. Community
  probing (tfife, comma Discord, 2026-12): on the grey connector "F" next to
  VCU1, the unpopulated positions (about a third) are the VCU's
  diode-protected sensor ground, the same as 4/338.EB pin 13, so **never use
  them as ground**. Only F pin 28 measured as chassis ground. Nobody has
  probed F for power. Polestar's wiring diagram ("Electronic stability control:
  power feed and ground", Polestar 2 2022 dual motor) agrees and adds to it:
  VCU1 F_IP28 **and** F_IP29 are 0.35 BK, spliced to a 2.0 BK chassis ground,
  and F_IP21 is a 0.35 RD fused feed (a different fuse from EB26). Volvo's
  network schematics name them: F28/F29 = KL31_1/KL31_2 (ground), F21 =
  KL30A. F also carries CAN_5 (Diagnostics & Connectivity, F22 L / F23 H),
  CAN_3 (Rear 1, F25 L / F26 H) and the rear levelling sensor (F3–F5). That is
  the VCU's own ground and supply, not spare pins. Not checked on the car. Before any design
  uses F.28, confirm it in VIDA and on the car. A 12 V feed would still have to
  come from outside the VCU, because 4/338.EB pin 26 is the VCU's own fused
  +30 (P3).

## Automated checks

Netlist checks (`board/check.sh`; 57 tests, each mutation asserting its reason):
- **bypass:** K1 NC joins J3↔J4 19/20.
- **coil supply:**
  - coil+ only through a diode from +15;
  - coil− only through an NMOS gated from VIN;
  - CR1 across the coil;
  - nothing under 47 kΩ loading +15 (P11–P13).
- **IN gating:** U1/U2 IN reach SBU1 only through a resistor. They're held low
  unless a FET driven from +15 releases them (P14).
- **no bridge:** nothing else touches the VCU side.
- **rejoin:** SBU1 low rejoins through U1/U2, and SBU1 has a path to GND.
- **termination:** present only when split.
- **pass-through:** includes 13 and 26, which never reach GND or VIN.
- **protection:**
  - D9;
  - U1/U2 behind R1 + D6, a BZT52C13 (P15);
  - the Q1 gate zener;
  - 2N7002 gates at most VIN/2;
  - no diode from +15 into VIN.
- **comma link:** the full J1 table, ESD per pair, and +15 → R6 → Q1.
- **BOM/footprints:**
  - every ref's exact MPN and LCSC;
  - pads present;
  - pad geometry against the drawings (K1, J2, J3/J4, U1/U2, SOT-23, the
    diode bands).
- **equivalence:** the netlist equals upstream plus P1, P4–P8 and P11–P14.

Layout checks (`board/check_layout.sh`):
- **DRC:** 0 violations and 0 unconnected, at every severity.
- **Board:** parity, the In1/In2 GND planes, return vias, VIN path width, the
  +30 path width, through-hole thermals, the new GND vias, and silk. That's 18
  mutations.
- **Enclosure:** 8 mutations.
- **Fab outputs:** byte-identical, fab BOM = schematic BOM, and the CPL frame.

## Design review, round 1 (2026-11-29)

Three independent reviews (electrical; layout and manufacturing; the check
suite) ran before ordering.

- **Schematic:** P12–P15 above.
- **Layout fixes:**
  - VIN to the comma widened from 0.5 mm. Most of J2 → J1 is now 1.0–1.5 mm
    on In2; about 7 mm at J1's VBUS fan-out stays 0.4–0.5 mm, between pins.
    ORDER.md asks for 1 oz inner copper for margin.
  - New parts kept off the lid's screw bosses (the enclosure check caught
    Q2/R9/R10 and Q3/R13 under them), and every new GND pad has its own via.
  - Upstream's vertical "Connect to …" labels moved to the back silk, where
    the new parts don't cover them.
  - Thermal reliefs on through-hole GND pads.
  - Upstream's back-silk "12v"/"GND" labels by J3.26/J3.13 renamed "+30 VCU" /
    "SGND VCU". Final: "+30" kept; the "GND" by pin 13 deleted, because
    "SGND" doesn't fit between J3's pads.
  - Silk text at least 0.15 mm.
  - J1's Edge.Cuts peg slot removed: JAE's drawing (SJ116123) has round locator holes only.
- **Check gaps closed:**
  - exact part per ref (`bom.check_parts`);
  - footprint pad geometry against the drawings;
  - the full J1 table and ESD per pair;
  - the coil and IN gating;
  - mutations that assert why they fail.
- **The VCU's current on pin 26 (+30), unknown:** closed by design. A 1.0 mm
  In2 path now runs J3.26 → J4.26 (`routes.THT_LINKS`, `link.tht_link`) in
  parallel with upstream's 0.2 mm F.Cu track; `layout.check_batt_path`
  requires it. (Upstream's track alone is good for about 0.7 A at a 10 °C
  rise.)

## Design review, round 2 (2026-11-29)

Three independent reviews ran on what round 1 changed. None found a blocker.
Fixed:
- **D9's footprint had no cathode mark** (upstream's). The copy in
  `harness_box.pretty` draws one.
- **Checks that gave false confidence,** each now with a mutation that must
  fail it:
  - LCSC numbers pinned per ref (JLC places by them);
  - SOT-23 and diode-band footprint geometry;
  - the VIN path's narrowest point (≥ 0.4 mm to each VBUS pin, ≥ 0.5 mm to
    the best one);
  - through-hole thermals;
  - a via for every new GND pad;
  - silk thickness and the back labels.

  `--rebuild` now runs the enclosure check too.
- **Layout:**
  - `widen()` touches only the J2 → J1 trunk.
  - A GND stitching via about every 5 mm in the large F.Cu pours.
  - Vias at least 0.2 mm from pads (0.1 mm only where nothing else fits).
- **Docs:**
  - P12's claim (≤ 0.15 mA still reaches GND with J2 off).
  - P11's "continuous" coil rating.
  - The BOM table, and ORDER's D6/CR1 rows.
  - Bring-up readings and the Q3 test.

**Accepted:**
- P14's limit (see P14).
- The VIN trunk's 0.7 mm pinch at a CAMERA_P via, with 1 oz inner copper
  required.
- Stock SOT-23 silk at 0.12 mm.
- New parts' references on F.Fab.

## Enclosure (Phase 4)

Upstream's case (`3D models/Case/Top.3mf`, `Bottom.3mf`) is kept. It fits the
new board; `board/checks/enclosure.py` checks this from the meshes. How the
case holds the board:
- **Screws:** two M3s go through the lid's bosses (Ø7.0, bore Ø3.4) and the
  board's Ø3.2 NPTH holes at (129.5, 76) and (155, 100) into the tray's floor
  holes. The two pairs of holes register within 0.1 mm.
- **Clamp:** the board sits on the tray's seat, which is the end ledges plus
  conical pedestals round the floor holes, at 5.45 mm. The bosses press its top
  face. Rim 23.4 − boss 16.3 − seat 5.45 = 1.65 mm, against the 1.62 mm board.
- **Fit and clearance:**
  - The outline fits inside the inner wall with 0.4–0.9 mm to spare.
  - No through-hole lead lands on the seat.
  - 2.5 mm is free below the board, and 17.3 mm from its top to the lid.
  - Every part SPEC.md added is an SMD at most 1.35 mm tall and clears the
    bosses.
- **Not checked:** part heights, because the 3D models aren't in the repo.

**Upstream's lid touches D9 (O10, fixed by a relief).** The boss over the
board hole at (155, 100) has a 0.4 mm chamfer at its tip. Within the bottom
0.3 mm, where copper and solder fillets stand, it reaches D9's pad-2 corner. D9
can't move: that would put pad 1 into CAMERA_N.
- **The relief:** `board/enclosure/notch_lid.py` writes
  `3D models/Case/Top_relief.3mf`. That is upstream's lid with that boss cut
  flat on its D9 side, 2.9 mm from the axis and 0.7 mm up from the tip. It
  removes 1.1 mm³ and leaves 0.5 mm to the pad and a 1.2 mm wall by the bore.
- **The check:** `enclosure.py` checks `Top_relief.3mf`, with no exception.
  A mutation test proves that upstream's `Top.3mf` fails at D9.
- **Printing:** print `Top_relief.3mf` with `Top.3mf`'s settings. Upstream's
  file is an Orca project; the relieved file is geometry only.

(The first estimate, 0.093 mm of overlap, assumed a plain cylinder. The
check now measures the boss's own sections.)

## Phases

0. Scope: done (`port/BRIEF.md` §6).
1. Facts: this file. Libraries extracted (DRC 32→12, ERC 83→10).
2. Schematic as SKiDL code, with checks: done (`board/`, `./board/check.sh`, now 57 tests).
3. Layout as code, with checks and fab outputs: done. `board/layout/build.py`
   patches upstream's board onto the netlist and runs freerouting for the rest.
   `./board/check_layout.sh` covers DRC (0 violations, 0 unconnected; upstream
   had 32), the layout checks (18 mutations today), and the fab outputs and
   CPL frame. Review blockers:
   - **3 (decoupling):** C1, C2.
   - **4 (D1 GND via):** upstream's Final already had one, 1.37 mm away.
   - **5 (In2):** GND pour on In2.
   - **Silk off the edge:** trimmed footprints.
   - **Duplicate vias:** removed.
   - **2 (fiducials):** not added, because JLC's rails carry fiducials when
     JLC panelizes. Decide at order time.
4. Enclosure: done. Upstream's tray, plus upstream's lid with one boss relieved (O10), checked against the board (see "Enclosure"); 8 mutations.
5. Order docs and bring-up: written. `board/ORDER.md` covers every JLC option
   with its reason, the placement-preview table and the pigtail;
   `board/BRINGUP.md` is the bench steps with pass criteria;
   `board/PIGTAIL.md` is the cable spec. Design reviews 1 and 2 are done, O9
   is resolved, and J3/J4 are ordered into JLC's private library. **Left:**
   - the JLC upload, with the placement-preview check;
   - the pigtail's length, measured in the car;
   - the bench and car items O4, O6, O7.
