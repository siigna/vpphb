# FlexRay research notes (VCU1, Volvo/Polestar CMA)

Research only. Nothing here is in the board design. Car work is the owner's
call. Read-only sniffing comes first. Injection is out of scope for now.

Sources:
- VIDA (XC40, 4/338.EB) and a Polestar 2 service-information set (2022 dual
  motor). Both are proprietary, kept outside git in
  `~/src/datasheets/volvo-harness-box/`.
- The comma Discord's FlexRay channel. Claims from there are marked
  "(community)" and are not checked here.

## Summary and next steps (2026-12)

**Where CMA stands:**
- tfife captures Volvo FlexRay. His accel/brake frame is in the dynamic
  segment; Volvo uses many dynamic slots (community).
- Splicing a payload on the fly works for that frame.
- Nobody has published Volvo frame IDs or a DBC.

**Before spending money, ask tfife:**
1. Which pair he taps (VCU1 27/28 to BCM2, or 29/30 to the CEM) and with what
   hardware.
2. The frame ID and layout of the accel/brake frame. Does it have a CRC-8 and
   counter, and is there a SecOC-style MAC?
3. His car's model and year (SecOC may differ by year), and whether he'd
   share captures.

**Our own first step**, read-only, on VCU1's FlexRay pins (27/28, then 29/30):
1. **Hardware:** Pi_Flex V1 (or a Pico 2 + NCV7383) with PiFlex-FW in SNIFF
   mode, on a laptop running on battery.
   - Sniffing needs no cluster configuration: PiFlex-FW decodes every frame
     on its own, at a fixed 10 Mbit/s (`FR_BITRATE_HZ`). If Volvo's bus runs
     slower, captures come out as garbage; check that first.
2. **Tap:** a short stub at this box's J3/J4 pins 27/28 (to BCM2) and 29/30
   (to the CEM); see the topology hypothesis. The box passes them
   through in copper, so no car wires are cut.
3. **Recordings:** ignition on and idle; a drive with ACC off; a drive with
   ACC on, including speed-up and slow-down.
4. **Analysis:**
   - Order by cycle and slot per channel (it checks tfife's "random IDs").
   - List static and dynamic slots.
   - Find frames that change with brake, speed and ACC state.
   - Look for CRC-8/counter bytes and MAC-looking random bytes.

**Cheap checks that need no FlexRay hardware**:
- **Termination:** with the car off and the box out, measure BP↔BM on the
  car's plug (the CEM end, pins 29/30) and on the VCU1 header. About 100 Ω
  means that end terminates; a few kΩ or more means it doesn't. That tells
  whether a MITM needs termination on one side or both.
- **Bit rate:** scope BP−BM on the box with ignition on (VIDA says "1–3 V,
  preferably measured with an oscilloscope"). The shortest bit is 100 ns at
  10 Mbit/s, 200 ns at 5 and 400 ns at 2.5.
- **Tap point:** J3/J4's pins are through-hole, so a sniffer can be soldered
  straight to the back of J4.27–30 with a short twisted pair, no board
  change. Keep the stub short; there's no Volvo figure for it.

**Not before then:** any transmit mode (27/28 goes to the brake module), or a
MITM board.

## What the CAN port already covers (Paper's opendbc)

`paper5590/opendbc`, branch `master-cma` (a fork of commaai/opendbc, MIT;
cloned to `~/src/github/paper5590/opendbc`), is the CAN side of the CMA port:
- **Cars:** XC40 Recharge 2021–23 (CMA), S60 Recharge 2024 (SPA), and
  Polestar 2 2020+ ("technically CMA, but appears to use SPA DBC for CAN 1
  bus").
- **DBCs:** `volvo_mid_1` (17 messages), `volvo_cma` (28),
  `volvo_front_1_cma` (4) and `volvo_front_1_spa` (3).
- **Lateral control works over Mid 1 CAN**, angle-based at 100 Hz:
  - LCA 0x58 and LCA_3 0x57 go from VCU1 to the PSCM;
  - LCA_2/4/5/6/7 are status messages, some spoofed;
  - each message has its own counters and checksums (custom, not AUTOSAR
    CRC-8).
- **Hands-on-wheel is already handled:** the PSCM message is spoofed to say
  hands on (an optional toggle with Pilot Assist), so no LIN emulation is
  needed.
- **FlexRay gaps in the code:** `carstate.py` has "blinkers TODO FlexRay"
  and "lock info TODO FlexRay". Longitudinal control isn't implemented, and
  cruise set speed and availability are TODOs. So the first FlexRay targets
  are turn signals, door/lock state and the accel/brake path (tfife's frame).
- **Bus mapping** (`safety/modes/volvo.h`):
  - bus 0 = the VCU1 side;
  - bus 1 = PT, the ECM side (Front 1 CAN);
  - bus 2 = the PSCM/BCM2/SAS/EGSM side, where steering commands are sent.

  This matches this board's J1 (VCU on CAN0, car harness on CAN2, Front 1
  on CAN1; SPEC O11).

**Polestar 2 bus list** (loopybunny.co.uk, passive listening, "still being
validated"): 11 CAN networks. Mid 1 CAN (500 kHz) has the gear selector,
steering wheel, steering column lock, power steering and VCU1. Front 2 CAN
has the HV battery, BECM, ECM and the exterior sound module.

## What VCU1's FlexRay pins connect to

VCU1 is 4/338, the "Vehicle Computational Unit 1". It has two FlexRay
branches, and each is a point-to-point link to one module (VIDA 4/338.EB for
the pins. Module numbers from the Polestar 2 wiring diagram "Electronic
stability control", whose subject BCM2 is 4/17, and loopybunny's module list):

| VCU1 pins | to | module |
|---|---|---|
| 27 BP / 28 BM | 4/17.A : 35 / 19 | 4/17 = BCM2 (Brake Control Module 2: ABS/ESC) |
| 29 BP / 30 BM | 4/56.EN : 27 / 28 | 4/56 = CEM (central electronics module) |

All four wires are 0.35 mm², GN (BP) / WH (BM). VIDA gives 1–3 V on each.

What this means:
- Point-to-point branches suit a man-in-the-middle: splitting one link affects
  only VCU1 and that one module.
- **The 27/28 branch is VCU1 ↔ the brake module.** It's the likely home of
  brake and decel requests, and of tfife's accel/brake frame (not confirmed).
  It is also a braking link, so any injection there is bench-first and
  extreme care.
- **The 29/30 branch to the CEM** carries the rest of the car's FlexRay
  traffic (the CEM links on to the IHU, DIM, SRS, VGM and ASDM; see the
  topology below). Volvo keeps the car configuration in the CEM, which
  matters if steering acceptance is a configuration flag.
- Still unknown:
  - which end of each link terminates it;
  - whether VCU1 is an active star;
  - the cluster timing (cycle length, static slots);
  - whether any frames are SecOC-authenticated. No public source was found.

## Polestar 2 FlexRay topology (loopybunny.co.uk)

Trevor Cook's interactive block diagram
(<https://loopybunny.co.uk/wiring/diagram.php>; 2021 Polestar 2 Pilot Plus
AWD; "for clarity not all modules are shown") draws these FlexRay links:

| link | note |
|---|---|
| VCU1 4/338 ↔ CEM 4/56 | matches VIDA's 29/30 |
| CEM ↔ IHU 4/185 (infotainment head unit) | |
| IHU ↔ DIM 5/1 (driver information) | |
| DIM ↔ SRS 4/176 | |
| VGM 4/314 (gateway) ↔ SRS | |
| ASDM 4/184 (Active Safety Domain Master) ↔ VGM | |

VIDA adds VCU1 27/28 ↔ BCM2 (4/17), which the diagram doesn't draw; it shows
BCM2 only on CAN_ABS_Braking (to the IEM and IHFA). An earlier version of
these notes read 4/17 as the SRS; the SRS is 4/176.

His CAN table (<https://loopybunny.co.uk/polestar/canbus_overview.html>,
"still validating") puts VCU1 on Mid 1 (with EGSM, SWM, SCL and EPAS),
Front 1, Front 3, Rear 1, and Diagnostics & Connectivity CAN. The forward
radar (FLR) reaches the ASDM over "Front CAN Exposed".

**Hypothesis: VCU1 is the arbiter between driver assist and the actuators.**
- The ASDM (driver-assist master) reaches the rest of the car only over
  FlexRay (to the VGM, then on via the SRS/DIM/IHU/CEM links) to VCU1's
  29/30 pair.
- VCU1 sends steering to the EPAS on Mid 1 CAN (Paper's DBC: LCA 0x58 "TX
  from VCU1 to PSCM"). It reaches propulsion (ECM/IHFA/IEM) on Front 1/3 and
  Rear 1 CAN, and **brakes over its own FlexRay pair to BCM2** (27/28).
- So:
  - ADAS requests probably come in on 29/30, from the CEM side.
  - Brake requests probably go out on 27/28 to BCM2.
  - This box sits on both. That's BMW's "find the module that arbitrates"
    pattern, and VCU1 is where openpilot's port already sits.
- Capture both pairs, read-only.

**Cheap check: is VCU1 a pass-through node?** With VCU1 unplugged, measure
on its header pins 27↔29 and 28↔30.
- About 0 Ω means VCU1 joins the two pairs internally (a pass-through node
  between BCM2 and the CEM). A MITM at VCU1 would then have to split both
  pairs.
- Open means two separate branches (or channels A and B).

**Wiring rule (Volvo):** the untwisted length of a FlexRay pair must not
exceed **10 mm**. That's from the service procedure "Joining cables": "Ensure
that the cable's untwisted length does not exceed 10 mm". `board/PIGTAIL.md`
follows it.

## Tools

| what | license | use here |
|---|---|---|
| Pi_Flex V1 (Damien Maguire, `damienmaguire/BMW-F11-EV-Conversion/Design/FlexRay`) | GPLv3 | sniffer/MITM hardware: Pico 2 + 2 × NCV7383 |
| PiFlex-FW (`Tom-evnut/PiFlex-FW`) | GPLv3 | firmware: SNIFF (boot default, never transmits) / BRIDGE / INJECT / SOURCE, panda-compatible USB, SavvyCAN host, E2E CRC-8 recompute |
| pico-flexray (`dynm/pico-flexray`) | none (don't copy) | the BMW/Mercedes/JLR openpilot MITM; reference only. Porting guide: its discussion #3 |
| cabana-flexray (`dynm/openpilot`, branch `cabana-flexray`) | MIT (openpilot) | viewing captures; demuxed signals must be plotted by hand |
| Saleae decoders (`I-CAN-hack/flexray-analyzer`, `robbederks/FlexRayAnalyzer`) | see repos | decode a transceiver's RXD from a logic analyzer, as a cross-check |
| sigrok-dumps `flexray/` | see repo | sample captures for testing a decoder on the bench |
| Paper's CMA opendbc (`paper5590/opendbc`, `master-cma`) | MIT | the Mid 1 CAN DBCs and port; its FlexRay TODOs are the targets |
| `Duet3D/CoreN2G` `CanFD2040.cpp` | unchecked | software CAN-FD on RP2040, for a FlexRay ↔ CAN-FD bridge to the comma |

GPLv3 and CERN-OHL-S don't mix, so a Pi_Flex-derived board stays a separate
design, not part of this repo.

CzokNorris's v3 board is a more complete development board (community):
- Each FlexRay pair and the watchdog has its own RP chip and OLED.
- The main RP detects ignition.
- It has signal relays for a copper bypass, TVS and EMI protection, a
  "Comma CANs" port and an OBD-C port.
- It costs about €100 to build at JLC, and he offers it at cost. He calls
  v1 unsafe and says v2 has issues.
- It's open source, but where the files are wasn't stated.

### Pi_Flex V1, from its netlist

- Pico 2 + 2 × NCV7383 (TSSOP-14), 4 × 100 nF, a 5-way terminal (BP2, BM2,
  GND, BP1, BM1).
- VCC (5 V) from the Pico's VBUS, VIO from its 3V3: **USB-powered only**.
- Nothing on the bus side: no TVS/ESD, common-mode choke, termination or
  bypass relay. ERRN and SPI are unused; BGE and STBN are shared.
- **Channel names differ between the board and the firmware.** The board's
  net BP1/BM1 (J1.4/5) is on IC2, which uses GPIO 6/4/5: that is PiFlex-FW's
  FR2. BP2/BM2 (J1.1/2) is IC1, on GPIO 26/28/27: FR1. Wire by the firmware's
  names.
- Its GND terminal ties the laptop's USB ground to the car. Use a laptop on
  battery, or a USB isolator, while sniffing.

## Lessons from other FlexRay ports (community)

**Method**
- Capture with a MITM between the bus and the ECU, so each frame's sender is
  known. The smallest exploring setup is 1 transceiver + 1 Pico 2.
- Start from the car's wiring diagram, and tap the bus where it's easy to
  reach.
- No harness can be bought; everyone builds one from the wiring diagrams.
  For CMA, this repo's VCU1 box is that harness for pins 27–30.
- A four-resistor passive snooper (PIO as comparator, no transceiver) has
  been suggested but not tried. Not for a car until the loading and the
  common-mode range on BP/BM are known.

**MITM hardware**
- **Forwarding latency matters.** With the Pico at 100 MHz, a powertrain DTC
  appeared within 10 min; at 150 MHz, none in a day. Forwarding latency was
  then cut from 50 to 30 ns. PiFlex-FW runs at 160 MHz.
- **A powered-off MITM must fall back to copper.** A bare Pico MITM breaks
  the bus when it loses USB power, and features drop out (BMW). That's this
  repo's K1 idea, and the v3 board's relays.
- **One MITM link at a time.** A gateway–EPS MITM ran flawlessly. Adding
  gateway–ESP as a second channel sometimes made the car report functions
  unavailable (Mercedes).
- The FlexRay board can take its commands over CAN instead of USB, freeing
  the comma's USB-C. A CMA FlexRay board could do that over a CAN pair through
  this box's J1, as Xile planned.

**Injection**
- **Splicing without a reliable preceding frame** (tfife, Volvo):
  - Verify the header as it arrives. If it's the target, switch to the
    spoofed payload at the next byte boundary.
  - The first bytes before the spoofed signal (any 3-byte run) must be the
    same in the real and the spoofed payload, to hide the switch jitter.
  - About 1 in 10,000 frames comes out a byte off, which his car tolerates.
  - Without such a layout, writing the whole payload might need an FPGA.
- **Suppress the original completely.** The car rejected steering every
  20–30 min until none of the original frames got through. After that, 2+
  hours clean (BMW).
- **Payloads carry end-to-end protection:** an AUTOSAR-style CRC-8 and
  counter that must be recomputed. The CRC parameters aren't always easy to
  find (pico-flexray has a CRC-8 search page).
- **SecOC is the big risk on newer cars.** BMW's SP2021 moved ADAS to CAN-FD
  and Ethernet, leaving FlexRay only between the EPS and DSC, possibly
  MAC-protected. A MAC'd frame can't be spoofed by splicing.
- Pointers into pico-flexray:
  - the header-detect branch in `src/flexray_bss_streamer.c` (commit
    177a313, around line 111) is where a spoof can hook in;
  - branch `codex/inject-frame-build-demo` builds whole frames and re-syncs
    the local clock each cycle; it could be extended to the dynamic segment
    by tracking minislots.

**Capture method** (pico-flexray discussion #3, an unfinished guide):
- Buy spare parts; a bad cable can damage ECUs. Disconnect the 12 V battery
  before connecting the MITM.
- The car should start with no warnings.
- Record routes in a safe place, with a fixed camera to line video up with
  the logs.
- Frames can be **cycle-multiplexed**: one slot ID carries different content
  depending on the cycle count (the "cycle base"). Demux by cycle before
  mapping bits. Cabana-flexray has demux and bit-demux views.

**Finding the control path**
- Look for any module that already commands or adds torque to the steering,
  not only the ADAS path. Mercedes: an ESP → EPS "additional rack force"
  signal gave lateral control on a car without lane keeping, with no coding.
- Steering acceptance can be a configuration flag. A Mercedes EPS reads the
  car configuration from the central module to decide whether to accept
  commands, so spoofing the configuration is an option. On CMA that would be
  the CEM.
- Find the module that arbitrates between ADAS requests and the actuators.
  On BMW it's the gateway (BDC) between the driver-assist module and the
  DSC/DME. The EPS also arbitrates internally: auto-park commands are only
  accepted in auto-park mode.
- Don't assume an unused field is unused. A BMW "steering torque" field left
  at 0 was really steering-angle rate; using it cut steering delay from 470
  to 425 ms.
- The car's existing ACC may be enough for longitudinal control (BMW).
- Hands-on detection: a BMW with a capacitive wheel needed its LIN "hands on"
  messages emulated. Find out how CMA detects hands before expecting lateral
  control to stay engaged.

## People

- **tfife:** captures Volvo FlexRay with Xile's sniffing board. He probed
  connector F (SPEC.md O12).
- **Xile:** built the first Volvo FlexRay sniffing board. Plans FlexRay →
  CAN-FD on a harness box.
- **Nitrogen:** pico-flexray author (BMW, Mercedes). Says "Volvo seems
  using lots of dynamic slots."
- **CzokNorris:** v3 development board.
- **Damien Maguire:** Pi_Flex; builds CzokNorris's boards too (OpenInverter).
- **Jaleel:** XC90 2024 (SPA) owner, offered to help.
