"""Every part on the board, with its JLCPCB/LCSC sourcing (SPEC.md "BOM / LCSC").

Upstream parts keep upstream's symbols and footprints (extracted into
`PCB Files/`), except J1-J4 and D9, whose footprints live in
`board/footprints/harness_box.pretty`: J1-J4 are upstream's minus the
silkscreen that overhangs the board edge (port/tools/trim_edge_silk.py); D9's
adds a cathode band (upstream's had none). CR1 and D10 keep upstream's symbol,
named 1N4148W-7-F; the parts are Semtech's 1N4148W (C81598) and CJ's BAV21W (C21565). LCSC numbers and stock are from JLCPCB's parts search on
2026-11-28. `jlc` is "basic" (no setup fee) or "extended".
"""

import os
from collections import namedtuple

from skidl import KICAD9, Part, lib_search_paths

PCB_FILES = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "PCB Files"))
lib_search_paths[KICAD9].append(PCB_FILES)

P = namedtuple("P", "lib sym fp value lcsc mpn mfr jlc stock")

PARTS = {
    # upstream parts
    "SW": P("My_Components", "Vishay DG419LEDY-T1-GE4", "My_Components:Vishay DG419LEDY-T1-GE4",
            "DG419LEDY-T1-GE4", "C2673265", "DG419LEDY-T1-GE4", "Vishay", "extended", 1958),
    "NMOS": P("My_Components", "DMN3200U-7", "My_Components:DMN3200U-7",
              "DMN3200U-7", "C461018", "DMN3200U-7", "Diodes Inc", "extended", 8770),
    # footprint: upstream's, plus a cathode band (upstream's had no polarity mark)
    "TVS": P("My_Components", "SMAJ16A", "harness_box:SMAJ16A",
             "SMAJ16A", "C74561", "SMAJ16A", "Littelfuse", "extended", 13748),
    "RELAY": P("2026-08-07_12-56-36", "G5V-2-H1_DC12", "My_Components:Omron G5V-2-H1-DC12",
               "G5V-2-H1 DC12", "C128021", "G5V-2-H1 DC12", "Omron", "extended", 10967),
    "ESD_CAN": P("My_Components", "PESD1CAN", "My_Components:PESD1CAN",
                 "PESD1CAN", "C15771", "PESD1CAN,215", "Nexperia", "extended", 94071),
    # C83528 (Diodes 1N4148W-7-F) read 0 in JLC's assembly stock at the BOM step
    # (2026-11-29, though LCSC showed 244k); same diode and SOD-123, Basic, in stock
    "D_1N4148W": P("2026-08-11_15-27-44", "1N4148W-7-F", "Footprints:SOD123_DIO",
                   "1N4148W", "C81598", "1N4148W", "Semtech", "basic", 4084401),
    # J3/J4 stock covers one board: JLC global sourcing (SPEC.md O5)
    "HARNESS32": P("My_Components", "JAE MX34032NF4", "harness_box:JAE MX34032NF4",
                   "MX34032NF4", "C5359473", "MX34032NF4", "JAE", "extended", 2),
    "USB_C": P("My_Components", "JAE DX07S024XJ1R1100 Generic", "harness_box:JAE DX07S024XJ1R1100",
               "DX07S024XJ1R1100", "C134113", "DX07S024XJ1R1100", "JAE", "extended", 778),
    "MOLEX4": P("My_Components", "Molex 2125280400", "harness_box:Molex 2125280400",
                "212528-0400", "C5354889", "2125280400", "Molex", "extended", 20),
    # 150 V / 250 mW anti-surge thick film (upstream's choice, kept for the new R1/R5 too)
    "R_120": P("My_Components", "ESR03EZPJ121", "My_Components:Rohm ESR03EZPJ121",
               "120", "C2846664", "ESR03EZPJ121", "Rohm", "extended", 67786),
    "R_1k": P("My_Components", "ESR03EZPJ102", "My_Components:Rohm ESR03EZPJ102",
              "1k", "C253329", "ESR03EZPJ102", "Rohm", "extended", 156463),
    # added (SPEC.md P4-P6, P12-P15)
    # 12.4-14.1 V (SPEC.md P15): the 16 V part's 17.1 V max plus its dynamic
    # resistance and drift reached DG419LE's 18 V abs max (Vishay 76432 p2)
    "Z_13V": P("Device", "D_Zener", "Diode_SMD:D_SOD-123",
               "BZT52C13", "C21570", "BZT52C13", "CJ", "extended", 6208),
    # D10, the series diode on the VCU's +15 (P12): 200 V working, for negative
    # +15 transients (the 1N4148W is 75 V VR; datasheet check, 2026-11-29)
    "D_BAV21W": P("2026-08-11_15-27-44", "1N4148W-7-F", "Footprints:SOD123_DIO",
                  "BAV21W", "C21565", "BAV21W", "CJ", "extended", 83985),
    # Q2, the coil's low-side switch (P12): 100 V, because on a positive +15
    # transient with J2 off it holds off the full voltage (load dump 65-87 V
    # unsuppressed; the 2N7002 is 60 V). VGS +-20 V, VGS(th) <= 2.8 V, RDS(on) 6 ohm
    "NMOS_BSS123": P("Transistor_FET", "BSS123", "Package_TO_SOT_SMD:SOT-23",
                     "BSS123,215", "C78962", "BSS123,215", "Nexperia", "extended", 182126),
    # SPEC.md P12/P14: coil and switch-input gating; VGS +-20 V, VGS(th) <= 2.5 V
    "NMOS_2N7002": P("Transistor_FET", "2N7002", "Package_TO_SOT_SMD:SOT-23",
                     "2N7002", "C8545", "2N7002", "CJ", "basic", 5594113),
    "R_47k": P("Device", "R", "Resistor_SMD:R_0603_1608Metric",
               "47k", "C25819", "0603WAF4702T5E", "UNI-ROYAL", "basic", 4465217),
    "R_10k": P("Device", "R", "Resistor_SMD:R_0603_1608Metric",
               "10k", "C25804", "0603WAF1002T5E", "UNI-ROYAL", "basic", 38740498),
    # 5.2-6.0 V: keeps Q1's gate inside DMN3200U's +-8 V VGS (DS31188 p2)
    "Z_5V6": P("Device", "D_Zener", "Diode_SMD:D_SOD-123",
               "BZT52C5V6", "C2119", "BZT52C5V6", "CJ", "extended", 28861),
    "C_100n_50V": P("Device", "C", "Capacitor_SMD:C_0603_1608Metric",
                    "100nF 50V", "C14663", "CC0603KRX7R9BB104", "YAGEO", "basic", 43475251),
}


def part(key, ref):
    d = PARTS[key]
    p = Part(d.lib, d.sym, value=d.value, footprint=d.fp, ref=ref, tag=ref)
    p.fields["LCSC"] = d.lcsc
    p.fields["MPN"] = d.mpn
    p.fields["Manufacturer"] = d.mfr
    p.fields["JLC"] = d.jlc
    if key == "NMOS_2N7002":  # the KiCad symbol points at onsemi's NDS7002A; this is CJ's part
        p.fields["Datasheet"] = "https://www.lcsc.com/datasheet/C8545.pdf"
    return p
