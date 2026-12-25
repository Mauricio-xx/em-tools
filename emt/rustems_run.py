"""RustEMS, tier peec: partial elements with thick metal. Writes its own GDS, stack and port files."""
import json
import subprocess

import gdstk
import numpy as np
from shapely import Point

from .case import IDEAL

AIR = 800.0  # um of air to the far ideal ground when the back of the chip is open


def _nm(x):
    return int(round(x * 1000))


def _terminal(case, metal, line, net, away=None):
    """away: point the terminal faces. Without it: the side of the line where the metal ends."""
    (xa, ya), (xb, yb) = line
    x, y, width = (xa + xb) / 2, (ya + yb) / 2, max(abs(xb - xa), abs(yb - ya))
    sides = {90: (0, 1), 270: (0, -1)} if abs(xb - xa) >= abs(yb - ya) else {0: (1, 0), 180: (-1, 0)}
    if away is not None:
        angle = max(sides, key=lambda a: sides[a][0] * (away[0] - x) + sides[a][1] * (away[1] - y))
    else:
        shape = case.metals[metal].shape
        angle = next((a for a, (u, v) in sides.items() if not shape.contains(Point(x + u, y + v))), min(sides))
    return dict(mode="coordinate", layer=metal, x_mm=x / 1e3, y_mm=y / 1e3, width_mm=width / 1e3, direction_deg=float(angle), net=net)


def files(case, folder):
    slabs, z = [], 0.0
    item = lambda n, a, b, eps, tand, sigma: dict(name=n, z_bottom_nm=_nm(a), z_top_nm=_nm(b), model=dict(
        kind="constant", eps_r=eps, tan_delta=tand, sigma_s_per_m=sigma))
    if case.backside == "open":
        slabs.append(item("AirBelow", -AIR, 0, 1.0, 0.0, 0.0))
    for name, t, eps, tand, sigma in case.slabs:
        slabs.append(item(name, z, z + t, eps, tand, sigma))
        z += t
    slabs.append(item("AirAbove", z, z + 500, 1.0, 0.0, 0.0))
    metals = [dict(name=m.name, role="signal", z_bottom_nm=_nm(m.z), thickness_nm=_nm(m.t), sigma_s_per_m=min(m.sigma, IDEAL),
                   roughness=dict(kind="smooth"), gds_drawing=[dict(layer=m.layer[0], datatype=m.layer[1])], gds_label=[])
              for m in sorted(case.metals.values(), key=lambda m: m.z)]
    vias = [dict(name=v.name, lower_layer=v.lower, upper_layer=v.upper, z_bottom_nm=_nm(v.z), thickness_nm=_nm(v.t), sigma_s_per_m=v.sigma,
                 resistance_ohm_per_cut=v.t / v.sigma / (float(np.mean([c.area for c in v.cuts])) * 1e-6),
                 gds_cut=[dict(layer=v.layer[0], datatype=v.layer[1])]) for v in case.vias.values()]
    (folder / "stack.json").write_text(json.dumps(dict(
        schema="rustems.stackup.v1", name=case.stack.stem, domain="ic", bottom_boundary="perfect_electric_conductor",
        top_boundary="open_half_space", dielectrics=slabs, conductors=metals, vias=vias), indent=1))
    ports, mid = [], lambda line: ((line[0][0] + line[1][0]) / 2, (line[0][1] + line[1][1]) / 2)
    for p in case.ports:
        if p.minus == "backside":
            raise SystemExit("RustEMS: a port to the back of the chip is not supported here")
        gap = p.kind == "gap"
        ports.append(dict(name=f"P{p.number}", kind="edge", z0_ohm=p.z0,
                          positive=_terminal(case, p.plus, p.line, f"P{p.number}", mid(p.minus_line) if gap else None),
                          negative=_terminal(case, p.minus, p.minus_line if gap else p.line, "GND_REF", mid(p.line) if gap else None)))
    (folder / "ports.json").write_text(json.dumps(dict(schema="rustems.ports.v1", ports=ports), indent=1))
    lib = gdstk.Library()
    top = lib.new_cell("MODEL")
    for m in case.metals.values():
        for p in getattr(m.shape, "geoms", [m.shape]):
            holes = [gdstk.Polygon(list(r.coords)[:-1]) for r in p.interiors]
            outer = gdstk.Polygon(list(p.exterior.coords)[:-1])
            top.add(*(gdstk.boolean(outer, holes, "not", layer=m.layer[0], datatype=m.layer[1]) if holes else
                      [gdstk.Polygon(outer.points, layer=m.layer[0], datatype=m.layer[1])]))
    for v in case.vias.values():
        for c in v.cuts:
            top.add(gdstk.Polygon(list(c.exterior.coords)[:-1], layer=v.layer[0], datatype=v.layer[1]))
    lib.write_gds(str(folder / "model.gds"))


def run(case, out, edge=None, threads=4, **_):
    folder = out.parent / "rustems"
    folder.mkdir(exist_ok=True)
    files(case, folder)
    f = case.freqs
    if len(f) > 2 and not np.allclose(np.diff(f), f[1] - f[0]):
        raise SystemExit("RustEMS solves evenly spaced frequencies only: use start, stop and points")
    cmd = ["rustems", "solve", str(folder / "model.gds"), "--stackup", str(folder / "stack.json"), "--ports", str(folder / "ports.json"),
           "--tier", "peec", "--device", "cpu", "--threads", str(threads), "--f-start-ghz", str(f[0]), "--f-stop-ghz", str(f[-1]),
           "--points", str(len(f)), "--format", "json", "--timing", "--out", str(out)]
    if edge:
        cmd += ["--max-edge-um", str(edge)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    (folder / "log.json").write_text(r.stdout + r.stderr)
    if r.returncode:
        raise SystemExit(f"RustEMS failed: {(r.stdout + r.stderr)[-1500:]}")
    d = json.loads(r.stdout)
    return dict(seconds=round(d["wall_ms"] / 1e3, 1), branches=d["payload"]["num_branches"], checks=d["payload"]["invariants"]["passed"],
                mesh=dict(edge=edge or "default"))
