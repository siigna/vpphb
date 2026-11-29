"""Prove the checks bite: each mutation of the real netlist must make its
check fail, the unmutated netlist must pass everything, and upstream's design
must fail exactly the checks SPEC.md's changes fix.

    python3 test_mutations.py [harness_box.net bom_jlcpcb.csv [upstream.net]] [TestName ...]

upstream.net is `kicad-cli sch export netlist` of the upstream schematic; the
upstream test is skipped if it isn't given.
"""

import os
import sys
import unittest

import bom
import equivalence
import safety
from netlist import Netlist

HERE = os.path.dirname(os.path.abspath(__file__))
NET = os.path.join(HERE, "..", "out", "harness_box.net")
BOM = os.path.join(HERE, "..", "out", "bom_jlcpcb.csv")
UPSTREAM_NET = None


def swap(nl, a, b):
    na, nb = nl.net_of(*a), nl.net_of(*b)
    nl.move(*a, nb)
    nl.move(*b, na)


class Mutations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = Netlist.load(NET)
        cls.rows = bom.read_bom(BOM)

    def bites(self, check, mutate, why=None):
        nl = self.base.copy()
        mutate(nl)
        fails = check(nl)
        self.assertTrue(fails, f"{check.__name__} did not catch the mutation")
        if why:  # caught for the intended reason
            self.assertTrue(any(why in m for m in fails), f"{check.__name__} failed, but not for {why!r}: {fails}")

    def test_baseline_passes(self):
        for name, fails in safety.run(self.base).items():
            self.assertEqual(fails, [], name)
        self.assertEqual(equivalence.check_equivalence(self.base), [])
        self.assertEqual(bom.check_bom(self.base, self.rows), [])
        self.assertEqual(bom.check_footprints(self.base), [])
        self.assertEqual(bom.check_parts(self.base), [])
        self.assertEqual(bom.check_footprint_geometry(self.base), [])

    # bypass
    def test_relay_nc_no_swapped(self):
        self.bites(safety.check_bypass, lambda nl: swap(nl, ("K1", "11"), ("K1", "9")))

    def test_relay_poles_crossed(self):
        self.bites(safety.check_bypass, lambda nl: swap(nl, ("K1", "11"), ("K1", "6")))

    # coil supply
    def test_coil_on_vin(self):
        self.bites(safety.check_coil_supply, lambda nl: nl.move("K1", "16", nl.net_of("J2", "4")))

    def test_ign_shorted_to_vin(self):
        def m(nl):  # IGN and VIN become one net
            vin = nl.net_of("J2", "4")
            for r, p in list(nl.nodes("J3", "25")):
                nl.move(r, p, vin)
        self.bites(safety.check_coil_supply, m)

    def test_flyback_reversed(self):
        self.bites(safety.check_coil_supply, lambda nl: swap(nl, ("CR1", "1"), ("CR1", "2")))

    # no bridge
    def test_car_side_tapped(self):
        self.bites(safety.check_no_bridge, lambda nl: nl.move("U1", "2", nl.net_of("J3", "20")))

    def test_car_camera_copper(self):
        self.bites(safety.check_no_bridge, lambda nl: nl.move("J4", "20", nl.net_of("J3", "20")))

    # rejoin
    def test_switch_nc_no_swapped(self):
        self.bites(safety.check_rejoin, lambda nl: swap(nl, ("U1", "2"), ("U1", "8")))

    def test_switch_in_off_sbu1(self):
        self.bites(safety.check_in_gating, lambda nl: nl.move("U2", "6", nl.net_of("J2", "4")), "different nets")

    # coil gating (P12), +15 loading (P13)
    def test_series_diode_bypassed(self):
        self.bites(safety.check_coil_supply, lambda nl: nl.move("K1", "16", nl.net_of("J3", "25")), "directly")

    def test_flyback_across_ign(self):
        self.bites(safety.check_coil_supply, lambda nl: nl.move("CR1", "1", nl.net_of("J3", "25")), "CR1")

    def test_coil_gate_on_ign(self):
        self.bites(safety.check_coil_supply, lambda nl: nl.move("R9", "1", nl.net_of("J3", "25")), "gate")

    def test_coil_gate_pulldown_gone(self):
        self.bites(safety.check_coil_supply, lambda nl: nl.move("R10", "2", None), "gate")

    def test_coil_low_side_on_gnd(self):
        self.bites(safety.check_coil_supply, lambda nl: nl.move("K1", "1", nl.net_of("J2", "3")), "coil-")

    def test_ign_divider_back_to_1k(self):
        def m(nl):
            nl.comps["R6"]["value"] = "1k"
        self.bites(safety.check_coil_supply, m, "loads +15")

    def test_gate_divider_over_half(self):
        def m(nl):
            nl.comps["R10"]["value"] = "100k"  # 8.2 V at 12 V, 17.7 V at the 26 V clamp
        self.bites(safety.check_coil_supply, m, "gate")

    # switch-input gating (P14)
    def test_in_straight_on_sbu1(self):
        def m(nl):
            for r, p in list(nl.nodes("U1", "6")):
                nl.move(r, p, nl.net_of("J1", "A8"))
        self.bites(safety.check_in_gating, m, "directly")

    def test_in_hold_fet_gone(self):
        self.bites(safety.check_in_gating, lambda nl: nl.move("Q3", "3", None), "holds")

    def test_release_fet_from_vin(self):
        self.bites(safety.check_in_gating, lambda nl: nl.move("Q4", "1", nl.net_of("J2", "4")), "+15")

    def test_coil_switch_back_to_60v(self):
        def m(nl):
            nl.comps["Q2"]["fields"]["MPN"] = "2N7002"
        self.bites(safety.check_protection, m, "100 V")

    def test_coil_diode_back_to_75v(self):
        def m(nl):
            nl.comps["D10"]["fields"]["MPN"] = "1N4148W"
        self.bites(safety.check_protection, m, "200 V")

    def test_vsw_zener_back_to_16v(self):
        def m(nl):
            nl.comps["D6"]["fields"]["MPN"] = "BZT52C16"
        self.bites(safety.check_protection, m, "13 V")

    def test_sbu1_floating(self):
        self.bites(safety.check_rejoin, lambda nl: nl.move("R3", "2", None))

    # termination
    def test_termination_always_on(self):
        self.bites(safety.check_termination, lambda nl: nl.move("R4", "1", nl.net_of("J4", "20")))

    def test_vcu_termination_missing(self):
        self.bites(safety.check_termination, lambda nl: nl.move("R5", "1", None))

    def test_termination_wrong_value(self):
        def m(nl):
            nl.comps["R4"]["value"] = "1k"
        self.bites(safety.check_termination, m)

    # pass-through
    def test_passthrough_cut(self):
        self.bites(safety.check_passthrough, lambda nl: nl.move("J4", "27", "CUT"))

    def test_passthrough_tapped(self):
        self.bites(safety.check_passthrough, lambda nl: nl.move("J1", "A5", nl.net_of("J3", "28")))

    def test_sensor_gnd_tied_to_gnd(self):
        def m(nl):
            gnd = nl.net_of("J2", "3")
            nl.move("J3", "13", gnd)
            nl.move("J4", "13", gnd)
        self.bites(safety.check_passthrough, m)

    def test_battery_feed_into_vin(self):
        def m(nl):
            vin = nl.net_of("J2", "4")
            nl.move("J3", "26", vin)
            nl.move("J4", "26", vin)
        self.bites(safety.check_passthrough, m)

    # protection
    def test_switch_on_raw_vin(self):
        self.bites(safety.check_protection, lambda nl: nl.move("U2", "4", nl.net_of("J2", "4")))

    def test_switch_clamp_missing(self):
        self.bites(safety.check_protection, lambda nl: nl.move("D6", "1", None))

    def test_switch_series_r_missing(self):
        self.bites(safety.check_protection, lambda nl: nl.move("R1", "1", None))

    def test_gate_zener_missing(self):
        self.bites(safety.check_protection, lambda nl: nl.move("D7", "1", None))

    def test_ign_or_diode_into_vin(self):
        self.bites(safety.check_protection, lambda nl: nl.add_part("D99", "Diode_SMD:D_SMA", "SS210", {"1": nl.net_of("J2", "4"), "2": nl.net_of("J3", "25")}))

    def test_tvs_reversed(self):
        self.bites(safety.check_protection, lambda nl: swap(nl, ("D9", "1"), ("D9", "2")))

    # comma link
    def test_can3_not_to_j2(self):
        self.bites(safety.check_comma_link, lambda nl: nl.move("J2", "2", None))

    def test_camera_pair_swapped(self):
        self.bites(safety.check_comma_link, lambda nl: swap(nl, ("J1", "B2"), ("J1", "B3")))

    def test_shell_floating(self):
        self.bites(safety.check_comma_link, lambda nl: nl.move("J1", "S4", None))

    def test_ign_divider_bypassed(self):
        self.bites(safety.check_comma_link, lambda nl: nl.move("R7", "1", None))

    # equivalence
    def test_unlisted_change(self):
        self.bites(equivalence.check_equivalence, lambda nl: nl.move("J3", "2", None))

    def test_unlisted_part(self):
        self.bites(equivalence.check_equivalence, lambda nl: nl.add_part("R99", "x:y", "R", {"1": "GND", "2": "VIN"}))

    def test_change_list_matters(self):
        self.assertTrue(equivalence.check_equivalence(self.base, changes=equivalence.CHANGES[:-1]))

    # BOM / footprints
    def test_lcsc_missing(self):
        def m(nl):
            nl.comps["D6"]["fields"]["LCSC"] = ""
        nl = self.base.copy()
        m(nl)
        self.assertTrue(bom.check_bom(nl, self.rows))

    def test_bom_row_missing(self):
        self.assertTrue(bom.check_bom(self.base, self.rows[:-1]))

    def test_footprint_pad_missing(self):
        self.bites(bom.check_footprints, lambda nl: nl.move("J1", "S9", nl.net_of("J2", "3")))

    # exact parts, footprint geometry (checks review, 2026-11-29)
    def test_r1_shorted(self):
        def m(nl):
            nl.comps["R1"]["fields"]["MPN"] = "0603WAF0000T5E"  # 0 ohm: undoes P5
        self.bites(bom.check_parts, m, "R1")

    def test_relay_coil_variant(self):
        def m(nl):
            nl.comps["K1"]["fields"]["MPN"] = "G5V-2-H1 DC5"
        self.bites(bom.check_parts, m, "K1")

    def test_relay_footprint_pads_swapped(self):
        import shutil
        import tempfile
        src = bom.footprint_file(self.base.comps["K1"]["footprint"])
        d = tempfile.mkdtemp()
        dst = os.path.join(d, os.path.basename(src))
        with open(src) as fh:
            t = fh.read()
        t = t.replace('(pad "9"', '(pad "TMP"').replace('(pad "11"', '(pad "9"').replace('(pad "TMP"', '(pad "11"')
        with open(dst, "w") as fh:
            fh.write(t)
        real = bom.footprint_file
        bom.footprint_file = lambda fp: dst if fp == self.base.comps["K1"]["footprint"] else real(fp)
        try:
            self.assertTrue(any("K1" in m for m in bom.check_footprint_geometry(self.base)))
        finally:
            bom.footprint_file = real
            shutil.rmtree(d)

    def with_footprint(self, ref, edit):
        """Run check_footprint_geometry with ref's footprint file edited by edit(text)."""
        import shutil
        import tempfile
        src = bom.footprint_file(self.base.comps[ref]["footprint"])
        d = tempfile.mkdtemp()
        dst = os.path.join(d, os.path.basename(src))
        with open(src) as fh:
            t = edit(fh.read())
        with open(dst, "w") as fh:
            fh.write(t)
        real = bom.footprint_file
        bom.footprint_file = lambda fp: dst if fp == self.base.comps[ref]["footprint"] else real(fp)
        try:
            return bom.check_footprint_geometry(self.base)
        finally:
            bom.footprint_file = real
            shutil.rmtree(d)

    def test_lcsc_swapped(self):
        def m(nl):
            nl.comps["R11"]["fields"]["LCSC"] = "C21189"  # an 0603 0 ohm part: JLC places by LCSC
        self.bites(bom.check_parts, m, "R11")

    def test_sot23_pads_swapped(self):
        swap = lambda t: t.replace('(pad "1"', '(pad "TMP"').replace('(pad "3"', '(pad "1"').replace('(pad "TMP"', '(pad "3"')  # noqa: E731
        self.assertTrue(any("Q2" in m for m in self.with_footprint("Q2", swap)))

    def test_j2_circuits_swapped(self):
        swap = lambda t: t.replace('(pad "1"', '(pad "TMP"').replace('(pad "3"', '(pad "1"').replace('(pad "TMP"', '(pad "3"')  # noqa: E731
        self.assertTrue(any("J2" in m for m in self.with_footprint("J2", swap)))

    def test_j2_mirrored(self):
        swap = lambda t: t.replace('(pad "1"', '(pad "TMP"').replace('(pad "2"', '(pad "1"').replace('(pad "TMP"', '(pad "2"')  # noqa: E731
        self.assertTrue(any("J2" in m for m in self.with_footprint("J2", swap)))

    def test_diode_band_missing(self):
        import re as _re
        def strip(t):  # drop every line across the body: no cathode band left
            return _re.sub(r'\t\(fp_line\s*\(start (-?[\d.]+) ([-\d.]+)\)\s*\(end \1 [-\d.]+\).*?\n\t\)\n', "", t, flags=_re.S)
        self.assertTrue(any("D10" in m for m in self.with_footprint("D10", strip)))

    def test_vbus_pin_off_vin(self):
        self.bites(safety.check_comma_link, lambda nl: nl.move("J1", "B4", None), "J1.B4")

    def test_esd_off_its_pair(self):
        self.bites(safety.check_comma_link, lambda nl: nl.move("D2", "1", nl.net_of("J3", "22")), "D2")

    def test_q1_gate_not_from_ign(self):
        self.bites(safety.check_comma_link, lambda nl: nl.move("R6", "1", nl.net_of("J2", "4")), "Q1")

    # old design: fails where SPEC.md's changes fix it, passes where it was right
    def test_upstream(self):
        if not UPSTREAM_NET:
            self.skipTest("no upstream.net given")
        nl = Netlist.load(UPSTREAM_NET)
        for c in nl.comps.values():  # upstream carries part names in Value, no MPN field
            c["fields"].setdefault("MPN", c["fields"].get("MFG Part #") or c["value"].removeprefix("Vishay "))
        res = safety.run(nl)
        for name in ("check_bypass", "check_no_bridge", "check_rejoin", "check_passthrough"):
            self.assertEqual(res[name], [], name)
        for name in ("check_coil_supply", "check_in_gating", "check_termination", "check_protection", "check_comma_link"):
            self.assertTrue(res[name], f"{name} passed on upstream, which lacks its fix")


if __name__ == "__main__":
    files = [a for a in sys.argv[1:] if os.path.isfile(a)]  # the rest are test names
    if len(files) >= 2:
        NET, BOM = files[:2]
    if len(files) >= 3:
        UPSTREAM_NET = files[2]
    unittest.main(argv=sys.argv[:1] + [a for a in sys.argv[1:] if a not in files], verbosity=1)
