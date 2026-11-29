"""Prove the layout checks bite: each mutation of the real board must make its
check (or DRC, as check_layout.sh judges it) fail, the unmutated board must
pass, and upstream's board must fail the checks for the blockers it had.

    kicad-python test_layout_mutations.py [harness_box.kicad_pcb] [TestName ...]
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

import pcbnew as K

import layout
from netlist import Netlist

HERE = os.path.dirname(os.path.abspath(__file__))
PCB = os.path.join(HERE, "..", "layout", "harness_box.kicad_pcb")
UPSTREAM = os.path.join(HERE, "..", "..", "PCB Files", "Passthrough_HarnessBox_Final.kicad_pcb")


def drc_clean(b):
    """Save b next to the real board's project files and run DRC there, as
    check_layout.sh does: True if no violation and nothing unconnected."""
    d = os.path.dirname(os.path.abspath(PCB))
    fd, path = tempfile.mkstemp(suffix=".kicad_pcb", dir=d)
    os.close(fd)
    pro = path[:-len(".kicad_pcb")] + ".kicad_pro"
    js = path + ".json"
    try:
        with open(os.path.join(d, "harness_box.kicad_pro")) as src, open(pro, "w") as dst:
            dst.write(src.read())
        b.Save(path)
        subprocess.run(["kicad-cli", "pcb", "drc", "--severity-all", "--format", "json", "-o", js, path],
                       capture_output=True, check=False)
        with open(js) as fh:
            r = json.load(fh)
        return not r["violations"] and not r["unconnected_items"]
    finally:
        for p in (path, pro, js, path[:-len(".kicad_pcb")] + ".kicad_prl"):
            if os.path.exists(p):
                os.remove(p)


def fp(b, ref):
    return next(f for f in b.GetFootprints() if f.GetReference() == ref)


def pad(b, ref, num):
    return next(p for p in fp(b, ref).Pads() if p.GetNumber() == num)


class LayoutMutations(unittest.TestCase):
    def setUp(self):
        self.b = K.LoadBoard(PCB)
        self.nl = Netlist.load(layout.NET)

    def bites(self, check):
        self.assertTrue(check(self.b, self.nl), f"{check.__name__} did not catch the mutation")

    def test_baseline_passes(self):
        for name, fails in layout.run(self.b, self.nl).items():
            self.assertEqual(fails, [], name)
        self.assertTrue(drc_clean(self.b), "the committed board is not DRC-clean")

    # parity
    def test_pad_on_wrong_net(self):
        pad(self.b, "K1", "16").SetNet(self.b.FindNet("VIN"))  # the coil back on VIN (P11 undone)
        self.bites(layout.check_parity)

    def test_sensor_ground_on_gnd(self):
        pad(self.b, "J3", "13").SetNet(self.b.FindNet("GND"))  # P2, withdrawn
        self.bites(layout.check_parity)

    def test_part_missing(self):
        self.b.Delete(fp(self.b, "D7"))
        self.bites(layout.check_parity)

    def test_wrong_footprint(self):
        fp(self.b, "J3").SetFPID(K.LIB_ID("My_Components", "JAE MX34032NF4"))  # edge silk untrimmed
        self.bites(layout.check_parity)

    # plane
    def test_signal_on_in1(self):
        t = K.PCB_TRACK(self.b)
        t.SetStart(K.VECTOR2I(K.FromMM(130), K.FromMM(80)))
        t.SetEnd(K.VECTOR2I(K.FromMM(132), K.FromMM(80)))
        t.SetLayer(K.In1_Cu)
        t.SetNet(self.b.FindNet("VSW"))
        self.b.Add(t)
        self.bites(layout.check_plane)

    def test_no_in2_pour(self):
        z = next(z for z in self.b.Zones() if z.GetNetname() == "GND")
        ls = z.GetLayerSet()
        ls.RemoveLayer(K.In2_Cu)
        z.SetLayerSet(ls)
        self.bites(layout.check_plane)

    # return vias
    def test_d1_via_removed(self):
        q = pad(self.b, "D1", "3").GetPosition()
        for v in [t for t in self.b.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() == "GND"]:
            if abs(v.GetPosition().x - q.x) < K.FromMM(2.1) and abs(v.GetPosition().y - q.y) < K.FromMM(2.1):
                self.b.Delete(v)
        self.bites(layout.check_return_vias)

    def test_via_in_pad(self):
        v = K.PCB_VIA(self.b)
        v.SetPosition(pad(self.b, "C2", "2").GetPosition())
        v.SetNet(self.b.FindNet("GND"))
        self.b.Add(v)
        self.bites(layout.check_return_vias)

    # round-2 review gaps
    def test_vin_narrowed(self):
        for t in self.b.GetTracks():
            if t.GetClass() == "PCB_TRACK" and t.GetNetname() == "VIN":
                t.SetWidth(K.FromMM(0.2))
        self.assertTrue(any("VIN" in m for m in layout.check_vin_path(self.b, self.nl)))

    def test_batt_path_gone(self):
        for t in [t for t in self.b.GetTracks() if t.GetNetname() == "PASS_26" and t.GetLayer() == K.In2_Cu]:
            self.b.Delete(t)  # back to upstream's 0.2 mm track alone
        self.assertTrue(any("+30" in m for m in layout.check_batt_path(self.b, self.nl)))

    def test_thermal_reverted(self):
        next(z for z in self.b.Zones() if z.GetNetname() == "GND").SetPadConnection(K.ZONE_CONNECTION_FULL)
        self.bites(layout.check_thermal)

    def test_new_gnd_via_gone(self):
        q = pad(self.b, "Q2", "2")
        for t in [t for t in self.b.GetTracks() if t.GetNetname() == "GND" and t.GetClass() == "PCB_TRACK"]:
            if q.HitTest(t.GetStart(), 0) or q.HitTest(t.GetEnd(), 0):
                self.b.Delete(t)  # the pad's link to its via
        self.assertTrue(any("Q2.2" in m for m in layout.check_new_gnd_vias(self.b, self.nl)))

    def test_silk_label_back(self):
        t = next(d for d in self.b.GetDrawings() if d.GetClass() == "PCB_TEXT" and d.GetText() == "+30")
        t.SetText("12v")
        self.assertTrue(any("12v" in m for m in layout.check_silk(self.b, self.nl)))

    def test_silk_too_thin(self):
        t = next(d for d in self.b.GetDrawings() if d.GetClass() == "PCB_TEXT")
        t.SetTextThickness(K.FromMM(0.09))
        self.assertTrue(any("under 0.15" in m for m in layout.check_silk(self.b, self.nl)))

    # DRC, as check_layout.sh judges it
    def test_drc_short(self):
        a, c = pad(self.b, "R4", "1").GetPosition(), pad(self.b, "R4", "2").GetPosition()
        t = K.PCB_TRACK(self.b)  # copper straight across R4: U1_NO onto CAMERA_N
        t.SetStart(a)
        t.SetEnd(c)
        t.SetLayer(K.F_Cu)
        t.SetNet(self.b.FindNet("U1_NO"))
        self.b.Add(t)
        self.assertFalse(drc_clean(self.b))

    def test_drc_open(self):
        for t in [t for t in self.b.GetTracks() if t.GetNetname() == "COMMA_P" and t.GetLayer() == K.In2_Cu]:
            self.b.Delete(t)  # P1's In2 leg to J2.2
        self.assertFalse(drc_clean(self.b))

    # old design
    def test_upstream_has_the_blockers(self):
        up = K.LoadBoard(UPSTREAM)
        self.assertTrue(layout.check_plane(up, None), "upstream has a GND pour on In2?")
        # review blocker 4 doesn't hold for the Final board: it already has a GND
        # via 1.37 mm from D1.3 (the review predates it). The check still guards it.
        self.assertEqual(layout.check_return_vias(up, None), [])


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.endswith(".kicad_pcb")]
    pcbs = [a for a in sys.argv[1:] if a.endswith(".kicad_pcb")]
    if pcbs:
        PCB = pcbs[0]
    unittest.main(argv=sys.argv[:1] + args, verbosity=1)
