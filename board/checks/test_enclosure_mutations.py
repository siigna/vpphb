"""Prove the enclosure check bites: each mutation of the real board must make
it fail for its own reason; the unmutated board must pass.

    kicad-python test_enclosure_mutations.py [harness_box.kicad_pcb]
"""

import sys
import unittest

import pcbnew as K

import enclosure

PCB = enclosure.PCB


def fp(b, ref):
    return next(f for f in b.GetFootprints() if f.GetReference() == ref)


def move(item, dx, dy):
    item.Move(K.VECTOR2I(K.FromMM(dx), K.FromMM(dy)))


class EnclosureMutations(unittest.TestCase):
    def setUp(self):
        self.b = K.LoadBoard(PCB)

    def fails_with(self, text):
        f = enclosure.run(self.b)
        self.assertTrue(any(text in m for m in f), f"expected a failure mentioning {text!r}, got {f}")

    def test_baseline_passes(self):
        self.assertEqual(enclosure.run(self.b), [])

    def test_new_part_under_boss(self):
        d6 = fp(self.b, "D6")
        d6.SetPosition(K.VECTOR2I(K.FromMM(129.5 + 3.0), K.FromMM(76.0)))  # beside the boss at hole (129.5, 76)
        self.fails_with("D6")

    def test_upstream_lid_hits_d9(self):
        lid = enclosure.LID
        enclosure.LID = "Top.3mf"  # upstream's lid, no relief (SPEC.md O10)
        try:
            self.fails_with("D9 2")
        finally:
            enclosure.LID = lid

    def test_d9_into_the_relieved_boss(self):
        move(fp(self.b, "D9"), 0.5, 0)  # the relief leaves 0.5 mm; this uses it up
        self.fails_with("D9")

    def test_hole_moved(self):
        h = next(d for d in self.b.GetDrawings() if d.GetLayer() == K.Edge_Cuts and d.GetShapeStr() == "Circle")
        move(h, 0.5, 0)
        self.fails_with("don't land")

    def test_board_thicker(self):
        self.b.GetDesignSettings().SetBoardThickness(K.FromMM(2.0))
        self.fails_with("clamps")

    def test_lead_on_pedestal(self):
        k1 = fp(self.b, "K1")  # put a relay lead over the pedestal round the hole at (155, 100)
        p = next(p for p in k1.Pads() if p.GetNumber() == "8")
        k1.SetPosition(k1.GetPosition() + K.VECTOR2I(K.FromMM(155.0 + 2.5) - p.GetPosition().x, K.FromMM(100.0) - p.GetPosition().y))
        self.fails_with("lead lands")

    def test_outline_grown(self):
        r = next(d for d in self.b.GetDrawings() if d.GetLayer() == K.Edge_Cuts and d.GetShapeStr() not in ("Circle",))  # the outline: KiCad calls it "Rect"
        r.SetEnd(r.GetEnd() + K.VECTOR2I(K.FromMM(2.0), 0))
        self.fails_with("outside the inner wall")


if __name__ == "__main__":
    pcbs = [a for a in sys.argv[1:] if a.endswith(".kicad_pcb")]
    if pcbs:
        PCB = pcbs[0]
    unittest.main(argv=sys.argv[:1] + [a for a in sys.argv[1:] if a not in pcbs], verbosity=1)
