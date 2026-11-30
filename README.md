# Volvo/Polestar Passthrough Harness Box

A small automotive harness pass-through box designed in KiCad, built for **Volvo/Polestar** CMA vehicles (XC40 / C40 / Polestar 2). It sits inline on the **VCU1 connector (4/338.EB)** and lets a comma device intercept Mid 1 CAN. It has a fail-safe copper bypass and is protected against automotive power-rail transients and ESD.

![Assembled board render, showing the VCU and CAR Harness connectors](3D%20models/Passthrough_HarnessBox_Final.png)

> This branch (`board-as-code`) reworks the design. The schematic is code (`board/schematic`), the board is built from upstream's layout (`board/layout`), and every check is mutation-tested. See [`SPEC.md`](SPEC.md) for the design and its sources, [`board/ORDER.md`](board/ORDER.md) for ordering, and [`board/BRINGUP.md`](board/BRINGUP.md) for the bench steps. The render above is upstream's; renders of this board in every JLC mask colour are in [`board/out/render/colors/`](board/out/render/colors/).

- **Board:** 82.2 × 43.2 mm, 4-layer (F.Cu / In1 GND / In2 GND + power / B.Cu).
- **Connectors:**
  - J3 / J4 are JAE MX34032NF4, for the VCU side through a plug-to-plug pigtail and the car-harness side.
  - J1 is USB-C to the comma device. **Use comma's cable, or a full-featured USB-C (USB 3.x) cable with SBU wired:** the CAN pairs ride the SuperSpeed pins (A2/A3, A10/A11, B10/B11) and the relay and ignition signals the SBU pins, which USB 2.0 and charge-only cables don't wire.
  - J2 is a Molex 212528-0400 for comma power from the OBD port. It is the box's only power and ground; the VCU connector has no chassis ground.
- **Fail-safe passthrough:** a DPDT relay (Omron G5V-2-H1 DC12) with its coil on ignition (+15). With the ignition off or the box unpowered, its normally-closed contacts join the Mid 1 CAN pair in copper.
- **Signal switching:** with the ignition on, two DG419LE switches (IN = SBU1) either rejoin the bus or split it and terminate each side with 120 Ω, as comma's own harness box does.
- **Protection:**
  - **VIN:** SMAJ16A TVS on VIN.
  - **Switch supply:** a 1 kΩ + 13 V zener (BZT52C13) clamp keeps the switches' supply under their 18 V maximum.
  - **Q1:** a 5.6 V zener on Q1's gate.
  - **ESD:** PESD1CAN diodes on the CAN pairs at the connectors (the comma's VCU-side pair on J1 A2/A3 has none of its own).

## Support

If you'd like to support the project and are planning to order a comma device, using my referral link would be appreciated: [refer.comma.ai/LJ2W8GG](https://refer.comma.ai/LJ2W8GG)

## License

Licensed under the [CERN Open Hardware Licence Version 2 - Strongly Reciprocal](LICENSE) (CERN-OHL-S-2.0).

## Disclaimer

This is a community hardware design shared as-is, with no warranty. It is designed specifically for Volvo/Polestar vehicles — using it on other platforms is unverified. **Use at your own risk.** Review the open questions in [SPEC.md](SPEC.md) and follow [board/BRINGUP.md](board/BRINGUP.md) on the bench before fabricating or installing in a vehicle.
