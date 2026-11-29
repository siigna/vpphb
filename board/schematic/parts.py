"""Every part on the board, with its JLCPCB/LCSC sourcing (SPEC.md "BOM / LCSC").

Upstream parts keep upstream's symbols and footprints (extracted into
`PCB Files/`). LCSC numbers and stock are from JLCPCB's parts search on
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
    "TVS": P("My_Components", "SMAJ16A", "My_Components:SMAJ16A",
             "SMAJ16A", "C74561", "SMAJ16A", "Littelfuse", "extended", 13748),
    "RELAY": P("2026-08-07_12-56-36", "G5V-2-H1_DC12", "My_Components:Omron G5V-2-H1-DC12",
               "G5V-2-H1 DC12", "C128021", "G5V-2-H1 DC12", "Omron", "extended", 10967),
    "ESD_CAN": P("My_Components", "PESD1CAN", "My_Components:PESD1CAN",
                 "PESD1CAN", "C15771", "PESD1CAN,215", "Nexperia", "extended", 94071),
    "D_1N4148W": P("2026-08-11_15-27-44", "1N4148W-7-F", "Footprints:SOD123_DIO",
                   "1N4148W-7-F", "C83528", "1N4148W-7-F", "Diodes Inc", "extended", 245428),
    # J3/J4 stock covers one board: JLC global sourcing (SPEC.md O5)
    "HARNESS32": P("My_Components", "JAE MX34032NF4", "My_Components:JAE MX34032NF4",
                   "MX34032NF4", "C5359473", "MX34032NF4", "JAE", "extended", 2),
    "USB_C": P("My_Components", "JAE DX07S024XJ1R1100 Generic", "My_Components:JAE DX07S024XJ1R1100",
               "DX07S024XJ1R1100", "C134113", "DX07S024XJ1R1100", "JAE", "extended", 778),
    "MOLEX4": P("My_Components", "Molex 2125280400", "My_Components:Molex 2125280400",
                "212528-0400", "C5354889", "2125280400", "Molex", "extended", 20),
    # 150 V / 250 mW anti-surge thick film (upstream's choice, kept for the new R1/R5 too)
    "R_120": P("My_Components", "ESR03EZPJ121", "My_Components:Rohm ESR03EZPJ121",
               "120", "C2846664", "ESR03EZPJ121", "Rohm", "extended", 67786),
    "R_1k": P("My_Components", "ESR03EZPJ102", "My_Components:Rohm ESR03EZPJ102",
              "1k", "C253329", "ESR03EZPJ102", "Rohm", "extended", 156463),
    # added (SPEC.md P3-P6)
    # 100 V 2 A Schottky; stands in for comma's STPS2H100ZFY (4 in stock), SMA, pad 1 = cathode
    "D_SS210": P("Device", "D_Schottky", "Diode_SMD:D_SMA",
                 "SS210", "C14996", "SS210", "MDD", "basic", 790570),
    # 15.3-17.1 V: above the 14.4 V running rail, below DG419LE's 18 V abs max (Vishay 76432 p2)
    "Z_16V": P("Device", "D_Zener", "Diode_SMD:D_SOD-123",
               "BZT52C16", "C2105", "BZT52C16", "CJ", "extended", 1652),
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
    return p
