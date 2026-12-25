"""Palace through gds2palace: the reference. Writes the usual gds2palace script, runs it, and Palace if asked."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import gdstk

TEMPLATE = '''"""Written by em-tools from {case}. Runs with gds2palace alone."""
from gds2palace import *

script_path = utilities.get_script_path(__file__)
model_basename = utilities.get_basename(__file__)
settings = dict({settings})
settings["sim_path"] = utilities.create_sim_path(script_path, model_basename)
settings["model_basename"] = model_basename

ports = simulation_setup.all_simulation_ports()
{ports}
materials, dielectrics, metals = stackup_reader.read_substrate(settings["SubstrateFile"], variable_overrides=settings["variable_overrides"])
layernumbers = metals.getlayernumbers()
layernumbers.extend(ports.portlayers)
polygons = gds_reader.read_gds(settings["GdsFile"], layernumbers, cellname=settings["cellname"], purposelist=settings["purpose"],
                               metals_list=metals, preprocess=settings["preprocess_gds"], merge_polygon_size=settings["merge_polygon_size"],
                               gds_boundary_layers=dielectrics.get_boundary_layers(), mirror=False, offset_x=0, offset_y=0, layernumber_offset=0)
settings.update(simulation_ports=ports, materials_list=materials, dielectrics_list=dielectrics, metals_list=metals,
                layernumbers=layernumbers, allpolygons=polygons)
config, data = simulation_setup.create_palace(ports.all_active_excitations(), settings)
utilities.create_run_script(settings["sim_path"])
print("CONFIG", config)
'''
PORT_LAYER = 900


def write(case, folder):
    folder.mkdir(exist_ok=True)
    raw, p = case.raw, case.raw.get("palace", {})
    lib = gdstk.read_gds(str(case.gds))
    cell = next(c for c in lib.cells if c.name == case.cell)
    unit = lib.unit / 1e-6
    for a in raw.get("add", []):
        (x0, y0, x1, y1) = (v / unit for v in a["rect"])
        cell.add(gdstk.rectangle((x0, y0), (x1, y1), layer=a["layer"]))
    lines = []
    for q in raw["port"]:
        layer = q.get("layer", PORT_LAYER + q["number"])
        if "segment" in q:
            (xa, ya), (xb, yb) = [[v / unit for v in point] for point in q["segment"]]
            w = 0.001 / unit
            cell.add(gdstk.rectangle((min(xa, xb), min(ya, yb)), (max(xa, xb) + w * (xa == xb), max(ya, yb) + w * (ya == yb)), layer=layer))
        where = (f'target_layername="{q["metal"]}", direction="{q["direction"]}"' if "metal" in q else
                 f'from_layername="{q["from"]}", to_layername="{q["to"]}", direction="Z"')
        lines.append(f'ports.add_port(simulation_setup.simulation_port(portnumber={q["number"]}, voltage=1, port_Z0=50, '
                     f'source_layernum={layer}, {where}))')
    lib.write_gds(str(folder / "model.gds"))
    f = case.freqs
    side, air = p.get("boundary", ["ABC"] * 6), p.get("air", 200.0)
    if case.backside == "ground":  # the ideal ground lies on the back of the chip, without air between them
        side, air = side[:4] + ["PEC"] + side[5:], [air] * 4 + [0, air]
    upward = {case.metals[q.plus].z > (case.metals[q.minus].z if q.minus in case.metals else -1) for q in case.ports if q.kind == "vertical"}
    if len(upward) > 1:
        raise SystemExit("gds2palace gives every vertical port the same direction: in this case some have the plus side below and some above")
    settings = dict(unit=1e-6, purpose=[0], GdsFile=str(folder / "model.gds"), cellname=case.cell, SubstrateFile=str(case.stack),
                    variable_overrides=raw.get("variables", {}), preprocess_gds=True, merge_polygon_size=p.get("merge", 2.0),
                    fstart=float(f[0]) * 1e9, fstop=float(f[-1]) * 1e9, fstep=float(f[1] - f[0]) * 1e9 if len(f) > 1 else 1e9,
                    refined_cellsize=p.get("cell", 2.0), cells_per_wavelength=10, meshsize_max=p.get("largest", 100.0),
                    order=p.get("order", 2), adaptive_mesh_iterations=p.get("adapt", 0), boundary=side,
                    margin=p.get("margin", 200.0), air_around=air, conductor_model=p.get("metal", "solve_inside"),
                    fill_factor_correction=True, preview_only=False, no_preview=True, no_gui=True)
    script = folder / "model.py"
    script.write_text(TEMPLATE.format(case=case.path.name, settings="\n    " + ",\n    ".join(f"{k}={v!r}" for k, v in settings.items()),
                                      ports="\n".join(lines)))
    return script


def prepare(case, out):
    folder = out.parent / "palace"
    script = write(case, folder)
    r = subprocess.run([sys.executable, str(script)], cwd=folder, capture_output=True, text=True)
    (folder / "mesh.log").write_text(r.stdout + r.stderr)
    config = [x.split(" ", 1)[1] for x in r.stdout.splitlines() if x.startswith("CONFIG ")]
    if r.returncode or not config:
        raise SystemExit(f"gds2palace failed, see {folder / 'mesh.log'}: {(r.stdout + r.stderr)[-1500:]}")
    return Path(config[0]) if Path(config[0]).is_absolute() else next(folder.rglob(Path(config[0]).name))


def run(case, out, threads=4, **_):
    import time

    config = prepare(case, out)
    solver = shutil.which("palace")
    if not solver:
        raise SystemExit(f"model ready in {config.parent}, no palace in this image: solve it elsewhere, then `emt import`")
    start = time.time()
    log = config.parent / "palace.log"
    with log.open("w") as f:  # one thread per MPI rank, and a log to read while it runs
        r = subprocess.run([solver, "-np", str(threads), config.name], cwd=config.parent, stdout=f, stderr=subprocess.STDOUT,
                           env={**os.environ, "OMP_NUM_THREADS": "1"})
    if r.returncode:
        raise SystemExit(f"Palace failed, see {log}: {log.read_text()[-1500:]}")
    collect(case, config.parent, out)
    return dict(seconds=round(time.time() - start, 1), mesh=case.raw.get("palace", {}))


def collect(case, folder, out):
    """port-S.csv of a Palace run to Touchstone at 50 ohm."""
    import csv
    import re

    import numpy as np
    import skrf

    table = sorted(Path(folder).rglob("port-S.csv"), key=lambda p: p.stat().st_mtime)
    if not table:
        raise SystemExit(f"no port-S.csv under {folder}")
    rows = [[x.strip() for x in r] for r in csv.reader(table[-1].open()) if r]
    head, body = rows[0], np.array([[float(x) for x in r] for r in rows[1:]])
    index = {}
    for k, h in enumerate(head):
        m = re.match(r"(\||arg\()S\[(\d+)\]\[(\d+)\]", h)
        if m:
            index.setdefault((int(m[2]), int(m[3])), {})[m[1]] = k
    n = max(i for i, _ in index)
    if len(index) != n * n:
        raise SystemExit(f"{table[-1]} has {len(index)} of {n * n} S-parameters: excite every port")
    s = np.zeros((len(body), n, n), complex)
    for (i, j), k in index.items():
        s[:, i - 1, j - 1] = 10 ** (body[:, k["|"]] / 20) * np.exp(1j * np.radians(body[:, k["arg("]]))
    if n != len(case.ports):
        raise SystemExit(f"{table[-1]} has {n} ports, the case has {len(case.ports)}")
    skrf.Network(f=body[:, 0], f_unit="GHz", s=s, z0=50).write_touchstone(str(out.with_suffix("")), form="ri")
