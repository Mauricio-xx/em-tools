"""One description of a structure for every solver: a TOML case file, a GDS layout and a gds2palace stack file.

All lengths are in micrometres. Heights are measured from the bottom of the lowest dielectric.
"""
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

import gdstk
import numpy as np
from shapely import Polygon, box
from shapely.ops import unary_union

IDEAL = 1e9  # S/m, stands for an ideal conductor where a solver needs a number
SHEET_T = 0.3  # thickness given to an ideal sheet of the stack
SHEET_LIFT = 0.05  # and its distance to the dielectric interface it lies on
TOUCH = 0.02


@dataclass
class Metal:
    name: str
    z: float
    t: float
    sigma: float
    layer: tuple
    shape: object = None


@dataclass
class Via:
    name: str
    lower: str
    upper: str
    z: float
    t: float
    sigma: float
    layer: tuple
    cuts: list = field(default_factory=list)


@dataclass
class Port:
    """kind "vertical": between the metals `minus` and `plus` along `line`.
    kind "gap": in one metal, from `line` (plus) to `minus_line`."""

    number: int
    kind: str
    plus: str
    minus: str
    line: tuple
    minus_line: tuple = None
    z0: float = 50.0


@dataclass
class Case:
    path: Path
    gds: Path
    cell: str
    stack: Path
    slabs: list  # (name, thickness, eps_r, tan_delta, sigma), bottom to top, without air above
    backside: str  # "open" or "ground"
    metals: dict
    vias: dict
    ports: list
    freqs: np.ndarray  # GHz
    raw: dict
    notes: list


def find_stack(name, folder):
    """A path beside the case file, or "gds2palace:NAME.xml" for a stack file of the gds2palace package."""
    if name.startswith("gds2palace:"):
        from gds2palace import utilities

        return Path(utilities.get_stackup_path(name.split(":", 1)[1]))
    return (folder / name).resolve()


def _frequencies(sweep):
    if "list" in sweep:
        return np.array(sweep["list"], float)
    return np.linspace(sweep["start"], sweep["stop"], int(sweep["points"]))


def _port(p, extent):
    n = int(p["number"])
    if "z0" in p:
        raise SystemExit(f"port {n}: z0 is not an option, every result is written at 50 ohm")
    if "layer" in p:
        x0, y0, x1, y1 = extent(p["layer"], p.get("datatype", 0), n)
    else:
        (xa, ya), (xb, yb) = p["segment"]
        x0, y0, x1, y1 = min(xa, xb), min(ya, yb), max(xa, xb), max(ya, yb)
    if "metal" in p:  # same meaning as target_layername and direction in gds2palace: the field points from plus to minus
        side = p["direction"].lower()
        side = side if side[0] in "+-" else "+" + side
        other = {"+": "-", "-": "+"}[side[0]] + side[1]
        sides = {"-y": ((x0, y0), (x1, y0)), "+y": ((x0, y1), (x1, y1)), "-x": ((x0, y0), (x0, y1)), "+x": ((x1, y0), (x1, y1))}
        return Port(n, "gap", p["metal"], p["metal"], sides[other], sides[side])
    middle = ((x0, (y0 + y1) / 2), (x1, (y0 + y1) / 2)) if x1 - x0 >= y1 - y0 else (((x0 + x1) / 2, y0), ((x0 + x1) / 2, y1))
    return Port(n, "vertical", p["to"], p["from"], middle)


def load(path):
    from gds2palace import stackup_reader

    path = Path(path).resolve()
    raw = tomllib.loads(path.read_text())
    folder, notes = path.parent, []
    gds, stack = (folder / raw["gds"]).resolve(), find_stack(raw["stack"], folder)
    library = gdstk.read_gds(str(gds))
    tops = {c.name: c for c in library.cells} if raw.get("cell") else {c.name: c for c in library.top_level()}
    cell = tops[raw["cell"]] if raw.get("cell") else next(iter(tops.values()))
    if len(tops) > 1 and not raw.get("cell"):
        raise SystemExit(f"{gds.name} has several top cells, name one with cell = ...: {sorted(tops)}")
    unit = library.unit / 1e-6
    added = raw.get("add", [])

    def shapes(layer, datatype=0):
        layer, datatype = int(layer), int(datatype or 0)
        drawn = [Polygon(p.points * unit).buffer(0) for p in cell.get_polygons(depth=None, layer=layer, datatype=datatype)]
        return [p for p in drawn if p.area > 0] + [box(*a["rect"]) for a in added if a["layer"] == layer]

    def extent(layer, datatype, number):
        """Box round a port shape, which may be a line without width."""
        drawn = [p.points * unit for p in cell.get_polygons(depth=None, layer=int(layer), datatype=int(datatype))]
        if not drawn:
            raise SystemExit(f"port {number}: nothing drawn on layer {layer}")
        points = np.concatenate(drawn)
        return *points.min(0), *points.max(0)

    materials, dielectrics, layers = stackup_reader.read_substrate(str(stack), variable_overrides=raw.get("variables", {}))
    stacked = sorted(dielectrics.dielectrics, key=lambda d: d.zmin)
    solid = [k for k, d in enumerate(stacked) if materials.get_by_name(d.material).eps > 1.01 or materials.get_by_name(d.material).sigma]
    stacked = stacked[solid[0]:solid[-1] + 1]  # air above and below is added by each solver, air inside the stack stays
    bottom, slabs = stacked[0].zmin, []
    for below, d in zip([None, *stacked], stacked):
        if below is not None and abs(d.zmin - below.zmax) > TOUCH:
            raise SystemExit(f"{stack.name}: {below.name} and {d.name} overlap or leave a gap, which only Palace can solve")
        if getattr(d, "gdsboundary", None) not in (None, ""):
            raise SystemExit(f"{stack.name}: {d.name} covers only part of the chip, which only Palace can solve")
        m = materials.get_by_name(d.material)
        slabs.append((d.name, d.zmax - d.zmin, float(m.eps), float(m.tand or 0), float(m.sigma or 0)))

    metals, vias, sheets, bricks = {}, {}, [], []
    for layer in layers.metals:
        found = shapes(layer.gds_layernum, layer.datatype)
        if not found:
            continue
        kind, key = layer.type, (int(layer.gds_layernum), int(layer.datatype or 0))
        z, t = layer.zmin - bottom, layer.zmax - layer.zmin
        material = materials.get_by_name(layer.material)
        sigma = float(material.sigma) if material is not None and material.sigma else IDEAL
        if kind == "CONDUCTOR":
            metals[layer.name] = Metal(layer.name, z, t, sigma, key, unary_union(found))
        elif kind == "VIA":
            vias[layer.name] = Via(layer.name, "", "", z, t, sigma, key, found)
        elif kind == "SHEET":
            if material is not None and getattr(material, "Rs", None):
                notes.append(f"{layer.name}: sheet resistance taken as an ideal conductor")
            sheets.append(Metal(layer.name, z, 0.0, IDEAL, key, unary_union(found)))
        else:
            bricks.append(layer.name)
    for s in sheets:  # an ideal sheet at the height of a drawn metal becomes part of that metal
        host = next((m for m in metals.values() if m.z - TOUCH <= s.z <= m.z + m.t + TOUCH), None)
        if host:
            host.shape = unary_union([host.shape, s.shape])
            notes.append(f"{s.name}: drawn as {host.name}, so it has the loss of that metal")
        else:
            metals[s.name] = Metal(s.name, max(s.z, 0) + SHEET_LIFT, SHEET_T, IDEAL, s.layer, s.shape)
    top = sum(s[1] for s in slabs)
    proud = [m.name for m in metals.values() if m.z + m.t > top + TOUCH]
    if proud:
        raise SystemExit(f"{', '.join(proud)} is higher than the flat dielectrics of {stack.name}: this stack describes a "
                         "conformal passivation. Use its planar version for the 2.5D solvers.")
    if bricks:
        notes.append("not in the 2.5D models: " + ", ".join(bricks))
    for v in list(vias.values()):
        below = [m for m in metals.values() if m.z - 3 * TOUCH <= v.z <= m.z + m.t + SHEET_LIFT + 3 * TOUCH]
        above = [m for m in metals.values() if m.z - 3 * TOUCH <= v.z + v.t <= m.z + m.t + 3 * TOUCH]
        lower = min(below, key=lambda m: min(abs(m.z + m.t - v.z), abs(m.z - v.z)), default=None)  # a MIM plate lies very near the metal below it
        upper = min(above, key=lambda m: min(abs(m.z - v.z - v.t), abs(m.z + m.t - v.z - v.t)), default=None)
        if not lower or not upper or lower is upper:
            notes.append(f"{v.name}: left out, no metal at one of its ends")
            del vias[v.name]
            continue
        v.lower, v.upper = lower.name, upper.name
    ports = sorted((_port(p, extent) for p in raw["port"]), key=lambda p: p.number)
    backside = raw.get("backside", "open")
    for p in ports:
        for name in (p.plus, p.minus):
            if name not in metals and not (name == "backside" and backside == "ground"):
                raise SystemExit(f"port {p.number}: {name} is not drawn in {gds.name}")
    return Case(path, gds, cell.name, stack, slabs, backside, metals, vias, ports, _frequencies(raw["sweep"]), raw, notes)
