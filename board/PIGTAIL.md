# VCU1 pigtail: cable specification (for a cable supplier)

A straight-through extension cable, plug to plug, for a JAE MX34 32-way
connection. One end mates the vehicle module's header (Volvo VCU1, connector
4/338.EB). The other end mates a JAE MX34032NF4 header on our board. **Every
position is wired pin n to pin n.**

## Parts (per cable)

| item | part | qty | note |
|---|---|---|---|
| plug housing | JAE MX34032SF4 | 2 | the mate of MX34032NF4 (JAE drawing SJ114408 / SJ114407) |
| terminal | JAE M34S75C4F2 | 38 | 19 positions × 2 ends. Takes 0.5–0.75 mm² wire (JAE MX34 catalogue); 0.35 mm² (22 AWG) would need M34S75C4F1 (0.22–0.35 mm²) instead, so every wire is 0.5 mm². Never put 22 AWG in an F2 |
| wire | automotive thin-wall (FLRY-B or equivalent), sizes below | 19 | all 0.5 mm² (the car's 0.35 mm² wires are fused upstream, so a heavier extension is safe) |

### Sourcing (checked 2026-11-29)

- **Terminal M34S75C4F2:** at LCSC, C570489 (21k in stock).
- **Plug MX34032SF4:** not at LCSC. Buy it from a JAE distributor.
- **Don't substitute MX34032SF1** (the variant LCSC lists). JAE's NF4 drawing
  (SJ114407 note 3) says the -1 and -4 variants differ in colour, polarization
  key and lock form, so an SF1 won't mate the VCU's or the box's -4 header.
- **Quantity:** 5 cables, one per box.

## Wiring (both ends identical, pin n to pin n)

The colours copy the vehicle's own (VIDA), so the cable reads like the car's
harness. VIDA repeats some: 19/20 and 21/22 are both BN/GN and BN/WH, and 23
and 32 are both GN/YE. So **label every wire with its position number at both
ends.** Another colour scheme is fine if this table is marked up to match.

| pos | signal | wire | colour | pair |
|---|---|---|---|---|
| 2 | LIN | 0.5 mm² | VT/WH | |
| 4 | LIN | 0.5 mm² | GN | |
| 11 | levelling sensor 5 V | 0.5 mm² | OG/WH | |
| 12 | levelling sensor signal | 0.5 mm² | YE | |
| 13 | levelling sensor ground | 0.5 mm² | GY | |
| 19 | Mid 1 CAN L | 0.5 mm² | BN/GN | A (twisted with 20) |
| 20 | Mid 1 CAN H | 0.5 mm² | BN/WH | A |
| 21 | Front 1 CAN L | 0.5 mm² | BN/GN | B (twisted with 22) |
| 22 | Front 1 CAN H | 0.5 mm² | BN/WH | B |
| 23 | Front 3 CAN L | 0.5 mm² | GN/YE | E (twisted with 24) |
| 24 | Front 3 CAN H | 0.5 mm² | WH/GN | E |
| 25 | +15 (ignition) | 0.5 mm² | BU/GN | |
| 26 | +30 (battery) | 0.5 mm² | RD | |
| 27 | FlexRay BP | 0.5 mm² | GN | C (twisted with 28) |
| 28 | FlexRay BM | 0.5 mm² | WH | C |
| 29 | FlexRay BP | 0.5 mm² | GN | D (twisted with 30) |
| 30 | FlexRay BM | 0.5 mm² | WH | D |
| 31 | coolant level return | 0.5 mm² | BU/BN | |
| 32 | coolant level signal | 0.5 mm² | GN/YE | |

Positions 1, 3, 5–10 and 14–18 are empty. The non-waterproof MX34 series has no cavity plugs; leave them open.

## Construction

- **Length L (plug face to plug face): ____ mm.** About 200 mm has worked in
  installs (comma Discord, 2026-11-29); measure in the car to confirm. Keep it
  as short as the box's mounting allows, because FlexRay (27–30) runs through
  it.
- **Twisted pairs:** A, B, C, D, E, about 30–40 twists per metre, untwisted
  for no more than 10 mm at each end (Volvo's own limit for FlexRay wire repairs).
- **Covering:** fabric tape or convoluted tube. Strain relief at both
  plugs.
- **Labels:** "VCU" on the end for the module and "BOX" on the other. The
  cable is symmetric; the labels are for installation.

## Acceptance (100 % of cables)

1. **Continuity:** each of the 19 used positions n, end to end, < 0.1 Ω.
2. **Isolation:** every used position against every other, > 10 MΩ at
   ≥ 50 V DC. No position connects to an empty cavity.
3. **Crimps:** pull force per JAE's MX34 terminal specification, on a
   sample from each crimp setup.
4. **Fit:** each plug latches into an MX34032NF4 header and holds.

Questions about the electrical side go to the purchaser. The pin functions
come from Volvo's wiring data for 4/338.EB.
