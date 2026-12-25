"""Draws silicon.gds: two 100 um x 100 um Metal1 pads, 100 um apart, with a narrow arm from each to a port in the middle."""
import sys
from pathlib import Path

import gdstk

lib = gdstk.Library()
top = lib.new_cell("SILICON_PADS")
for side in (-1, 1):
    pad = gdstk.rectangle((50, -50), (150, 50), layer=8)
    arm = gdstk.rectangle((2.5, -3), (50, 3), layer=8)
    for shape in gdstk.boolean(pad, arm, "or", layer=8):
        top.add(shape if side > 0 else shape.mirror((0, 0), (0, 1)))
top.add(gdstk.rectangle((-2.5, -3), (2.5, 3), layer=201))
lib.write_gds(Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent) / "silicon.gds")
