# Bring-up (bench only)

Step by step, each with its pass criterion. Stop at the first failure. These
are bench steps only; the car is your call (SPEC.md).

What you need:
- a bench supply, current-limited;
- a multimeter;
- a USB-C breakout (to reach J1's pins);
- for step 6, two CAN adapters with a 120 Ω terminator each.

Pin names are as in SPEC.md. J3 is the VCU side, J4 the car-harness side.
"Red on X" means the meter's + lead is on X.

**Grounds:** every supply's −, the meter's black lead and every CAN adapter's
GND go to **J2.3**, the box's only ground. Never use J3/J4.13: that is the
VCU's sensor-ground output, not ground.

## 1. Look before power

| check | pass |
|---|---|
| D9, CR1, D6, D7, D10 cathode bands | on pad 1, as ORDER.md's placement table |
| U1, U2 pin-1 dots; Q1–Q4, D1–D3, D8 orientation | as ORDER.md |
| no solder bridges on J1 (0.5 mm pitch) | by eye, or with a loupe |

## 2. Unpowered (meter, nothing connected)

| measure | pass | why |
|---|---|---|
| J3.n ↔ J4.n for n = 2, 4, 11, 12, 13, 21–32 | < 0.5 Ω each | pass-through copper |
| J3.19 ↔ J4.19, J3.20 ↔ J4.20 | < 0.5 Ω | K1's NC contacts: unpowered = stock (Requirement 1) |
| J3.20 ↔ J1.A2 | open | K1's NO is open |
| J4.19 ↔ J4.20 | > 1 kΩ | no termination switched in while unpowered |
| J3.13 ↔ GND (J2.3), J3.26 ↔ J2.4 | open | the VCU's sensor ground and +30 never touch the box's GND/VIN (P2/P3 withdrawn) |
| J1.B11 ↔ J2.2, J1.B10 ↔ J2.1 | < 0.5 Ω | CAN3 to comma power (P1) |
| J1.A8 (SBU1) ↔ GND | 240 Ω ± 5 % | R2 + R3 |
| red on J3.25 (IGN), black on GND | > 50 kΩ | D10 blocks the coil path until Q2 is on; R6 + R8 = 94 kΩ |
| red on J2.4 (VIN), black on GND | 44–50 kΩ | R9 + R10 and R12 + R13 (94 kΩ each) in parallel; D9, D6 only leak |

## 3. Power on J2 only (12.0 V, limit 100 mA, IGN open)

| measure | pass | why |
|---|---|---|
| supply current | < 1 mA | DG419LE µA, D9/D6 leakage |
| J1 A4/A9/B4/B9 (VBUS) | 12.0 V | VIN to the comma |
| U1/U2 pin 4 (VSW) | 11.9–12.0 V | R1 drops < 0.1 V (D6, 12.4–14.1 V, conducts only above about 12.4 V) |
| U1/U2 pin 6 (IN), with 5.0 V into J1.A8 (SBU1, limit 50 mA) | < 0.3 V | Q3 holds IN low with IGN off, even with SBU1 driven (P14); SBU1 alone would read 0 V through R2 + R3 |
| K1 | stays released (no click) | the coil is on IGN, not VIN (P11) |
| J3.20 ↔ J4.20 | < 0.5 Ω | still copper (K1 released) |
| reverse J2 briefly (limit 100 mA) | supply limits, nothing warms | D9 conducts forward: the polarity check |

## 3b. Ignition on, J2 off (J3.25 = 12.0 V, limit 50 mA; J2 unplugged)

| measure | pass | why |
|---|---|---|
| IGN current | < 0.3 mA | with comma power off, Q2 is off: no coil current; only R6 + R8 (P12, P13) |
| K1 | stays released | |
| J3.20 ↔ J4.20 | < 0.5 Ω | copper |

## 4. Ignition on (J3.25 = 12.0 V from a second channel, limit 50 mA; J2 still 12 V)

| measure | pass | why |
|---|---|---|
| K1 | clicks | |
| IGN current | 10–14 mA | coil (12 V − D10's ≤ 0.9 V) / 960 Ω ± 10 %, plus 0.13 mA through R6 + R8 |
| Q1 gate (D7 cathode) | 4.3–6.0 V, and ≤ IGN/2 | IGN/2 through 47k/47k; D7 (5.6 V) only bends it at µA, below its 5 mA tolerance band (P4, P13) |
| J1.B8 (SBU2) ↔ GND | about 1 kΩ | R7 through Q1: "ignition pulls SBU2 low" |
| J3.20 ↔ J4.20 | 10–25 Ω | the bus rejoined through K1 NO and U1 NC (Ron 11–18 Ω), with SBU1 low |
| J4.19 ↔ J4.20 | > 1 kΩ | joined, not terminated |

## 5. Split (SBU1 = 5.0 V into J1.A8, limit 50 mA; IGN and J2 on)

| measure | pass | why |
|---|---|---|
| SBU1 current | 19–23 mA | 5 V into 240 Ω (with IGN on, Q3 is off and R11 carries ≤ 1 µA) |
| J3.20 ↔ J4.20 | > 10 kΩ | split |
| J4.19 ↔ J4.20 | 125–140 Ω | R4 + U1's Ron: the car-harness side terminated |
| J1.A2 ↔ J1.A3 | 125–140 Ω | R5 + U2's Ron: the comma's VCU side terminated (P7) |
| drop IGN, SBU1 still 5 V | K1 releases; J3.20 ↔ J4.20 < 0.5 Ω; **J4.19 ↔ J4.20 > 1 kΩ** | ignition off = copper and no termination, whatever SBU1 does (P14) |

## 6. CAN through the box

Put one CAN adapter on J3 19/20 and one on J4 19/20, each with its own 120 Ω.
Run at 500 kbit/s, and at Mid 1 CAN's real rate once O6 is known (FD too, if
it is FD).

| state | pass |
|---|---|
| unpowered | frames both ways, no errors over 1 minute |
| J2 + IGN on, SBU1 low | frames both ways, no errors (through U1/U2) |
| SBU1 high | each side sees no frames from the other; error-free on each side alone |

## 7. With the comma (O4)

Plug the comma into J1 (J2 and IGN on), with comma's cable or a full-featured
USB 3.x cable with SBU wired. A USB 2.0 or charge-only cable has no SuperSpeed
or SBU wires, so CAN and the relay signal never reach the comma.

| measure | pass |
|---|---|
| J1.A8 (SBU1) while not intercepting | < 0.8 V (the bus joined) |
| J1.A8 while openpilot intercepts | ≥ 3.1 V in the car (2.6 V is DG419LE's typical threshold at VL = 12 V; the datasheet has no guaranteed figure there, so keep margin). R11 adds 10 kΩ in series to IN, with no load behind it |
| the comma reports the harness and ignition | as in its logs |

Write down the SBU1 voltages: they close SPEC.md O4.
