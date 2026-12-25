"""Draws mim.gds: a 30 um x 15 um MIM capacitor of SG13G2 with a feed on each side, over an ideal ground strip at the ports."""
import sys
from pathlib import Path

import gdstk

lib = gdstk.Library()
top = lib.new_cell("MIM_30x15")
for layer, (x0, y0, x1, y1) in {
    67: (-1, -1, 31, 16), 36: (0, 0, 30, 15), 129: (1, 1, 29, 14), 126: (0.5, 0.5, 60, 14.5), 250: (-45, -5, 75, 20),
}.items():
    top.add(gdstk.rectangle((x0, y0), (x1, y1), layer=layer))
top.add(gdstk.rectangle((-30, 0.5), (-1, 14.5), layer=67))
lib.write_gds(Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent) / "mim.gds")
