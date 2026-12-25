"""Run in the image: docker run --rm -v "$PWD:/w" -w /w --entrypoint python em-tools -m unittest discover -s tests"""
import json
import tempfile
import unittest
from pathlib import Path

import gdstk
import numpy as np
import skrf

from emt import case, circuitrf_run, net, rustems_run

CASE = """
gds = "a.gds"
stack = "gds2palace:SG13G2_FEM_200um.xml"
[sweep]
start = 1
stop = 5
points = 5
[[add]]
layer = 250
rect = [-20, -20, 20, 5]
[[port]]
number = 1
segment = [[-3, 0], [3, 0]]
from = "SUBGND"
to = "TopMetal1"
[[port]]
number = 2
layer = 202
metal = "TopMetal2"
direction = "-y"
"""


class Cases(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        lib = gdstk.Library()
        top = lib.new_cell("A")
        for layer, (x0, y0, x1, y1) in ((126, (-3, 0, 3, 50)), (133, (-2, 45, 2, 49)), (134, (-3, 44, 3, 90)), (134, (-9, 95, 9, 99)), (202, (-3, 90, 3, 95))):
            top.add(gdstk.rectangle((x0, y0), (x1, y1), layer=layer))
        lib.write_gds(self.dir / "a.gds")
        (self.dir / "a.toml").write_text(CASE)
        self.case = case.load(self.dir / "a.toml")

    def test_heights(self):
        m = self.case.metals
        self.assertAlmostEqual(sum(s[1] for s in self.case.slabs), 200.0, 3)
        self.assertAlmostEqual(m["TopMetal2"].z - m["TopMetal1"].z, 4.8, 3)
        self.assertEqual((self.case.vias["TopVia2"].lower, self.case.vias["TopVia2"].upper), ("TopMetal1", "TopMetal2"))

    def test_gap_port_points_from_plus_to_minus(self):
        p = self.case.ports[1]
        self.assertEqual((p.line[0][1], p.minus_line[0][1]), (95, 90))

    def test_rustems_terminals_face_out_of_the_metal(self):
        rustems_run.files(self.case, self.dir)
        ports = json.loads((self.dir / "ports.json").read_text())["ports"]
        self.assertEqual(ports[0]["positive"]["direction_deg"], 270)
        self.assertEqual((ports[1]["positive"]["direction_deg"], ports[1]["negative"]["direction_deg"]), (270, 90))

    def test_circuitrf_stack_is_as_high_as_the_case(self):
        with self.assertRaises(SystemExit):  # port 2 lies across a gap
            circuitrf_run.files(self.case, self.dir, None, "pair")
        self.case.ports = self.case.ports[:1]
        circuitrf_run.files(self.case, self.dir, None, "pair")
        rows = json.loads((self.dir / "tech/model.ctech").read_text())["Stackup"]["Layers"]
        total = sum(r["ThicknessDbu"] for r in rows if r["Name"] not in ("Backside", "AirBelow"))
        self.assertAlmostEqual(total / 1000, 200.0, 2)

    def test_via_beside_a_mim_starts_at_the_metal_below(self):
        lib = gdstk.Library()
        top = lib.new_cell("A")
        for layer in (67, 36, 129, 125, 126, 250):
            top.add(gdstk.rectangle((0, 0), (10, 10), layer=layer))
        lib.write_gds(self.dir / "m.gds")
        (self.dir / "m.toml").write_text(CASE.split("[[add]]")[0].replace("a.gds", "m.gds")
                                         + '[[port]]\nnumber = 1\nsegment = [[0, 5], [5, 5]]\nfrom = "SUBGND"\nto = "TopMetal1"\n')
        c = case.load(self.dir / "m.toml")
        self.assertIn("MIM", c.metals)
        self.assertEqual((c.vias["TopVia1"].lower, c.vias["TopVia1"].upper), ("Metal5", "TopMetal1"))
        self.assertEqual(c.vias["Vmim"].lower, "MIM")


class Numbers(unittest.TestCase):
    def test_series_branch(self):
        """2 ohm and 1 nH between the ports, 20 fF from each port to ground."""
        f = np.linspace(0.1, 60, 600)
        w = 2e9 * np.pi * f
        y, c = 1 / (2 + 1j * w * 1e-9), 1j * w * 20e-15
        s = skrf.network.y2s(np.moveaxis(np.array([[y + c, -y], [-y, y + c]]), 2, 0))
        path = Path(tempfile.mkdtemp()) / "a"
        skrf.Network(f=f, f_unit="GHz", s=s, z0=50).write_touchstone(str(path))
        g, v = net.curves(f"{path}.s2p", "inductor", [[1, 2]])
        self.assertAlmostEqual(v["L pH"][0], 1000, 0)
        self.assertAlmostEqual(v["R ohm"][0], 2, 3)
        self.assertAlmostEqual(v["C fF"][0], 40, 2)
        # 10 fF in parallel with the branch: the zero of Im(Z), with the small shift of R
        srf = np.sqrt(1 / (1e-9 * 10e-15) - (2 / 1e-9) ** 2) / 2e9 / np.pi
        self.assertAlmostEqual(net.peaks(g, v)["Q"]["srf"], srf, 0)

    def test_no_reading_between_distant_points(self):
        f = np.array([0.03, 1.4, 3.3, 6.3])
        self.assertIsNone(net._at(5, f, f))
        self.assertEqual(net._at(1.4, f, f), 1.4)
        self.assertIsNone(net._at(5.05, np.arange(1, 10.0), np.arange(1, 10.0)))
        self.assertAlmostEqual(net._at(5.05, np.arange(1, 10.0, 0.5), np.arange(1, 10.0, 0.5)), 5.05)


if __name__ == "__main__":
    unittest.main()
