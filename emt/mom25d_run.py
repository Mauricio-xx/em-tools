"""mom25d.skeleton: method of moments with thick metal as several sheets and conducting silicon."""
import time

import numpy as np

UM = 1e-6
MESH = {"fast": (2.0, 6.0, 2), "normal": (2.0, 6.0, 4), "fine": (1.0, 4.0, 4), "film": (0.3, 1.5, 2)}  # edge cell, cell, sheets; film: thin capacitors


def run(case, out, mesh=None, edge=None, cell=None, sheets=None, accuracy=1e-3, **_):
    from mom25d.skeleton import Slab, Structure

    mesh = mesh or case.raw.get("mom25d", {}).get("mesh", "normal")
    e, c, n = MESH[mesh]
    e, c, n = edge or e, cell or c, sheets or n
    chip = Structure([Slab(t * UM, eps, tand, sigma) for _, t, eps, tand, sigma in case.slabs],
                     bottom="gnd" if case.backside == "ground" else "air")
    grounds = {p.minus for p in case.ports if p.kind == "vertical"} - {p.plus for p in case.ports}
    for m in case.metals.values():
        plane = m.name in grounds  # one sheet and a coarser mesh are enough for a return plane
        thin = m.t < 0.6
        chip.add_metal(m.name, m.z * UM, m.t * UM, m.sigma, sheets=1 if plane else min(n, 2) if thin else n, ground=plane)
        for p in getattr(m.shape, "geoms", [m.shape]):
            chip.add_polygon(m.name, _scaled(p))
    for v in case.vias.values():
        chip.add_via_layer(v.name, v.lower, v.upper, v.sigma)
        for p in v.cuts:
            chip.add_polygon(v.name, _scaled(p))
    metre = lambda line: tuple(tuple(x * UM for x in p) for p in line)
    for p in case.ports:
        minus = "gnd" if p.minus == "backside" else p.minus
        chip.add_port(f"P{p.number}", p.plus, minus, line=metre(p.line),
                      minus_line=metre(p.minus_line) if p.minus_line else None, z_ref=p.z0)
    start = time.time()
    grid = chip.mesh(edge=e * UM, cell=c * UM, **({"largest": 2 * UM} if mesh == "film" else {}))
    result = chip.sweep(case.freqs * 1e9, mesh=grid, accuracy=accuracy)
    result.write_touchstone(str(out))
    return dict(seconds=round(time.time() - start, 1), solved=len(result.solved), estimate=float(np.max(result.error)),
                mesh=dict(edge=e, cell=c, sheets=n))


def _scaled(p):
    from shapely import affinity

    return affinity.scale(p, UM, UM, origin=(0, 0))
