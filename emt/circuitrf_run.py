"""circuitRF, planar full-wave solver with thick metal. Writes a workspace: technology, layout with port labels, setup."""
import json
import re
import subprocess
import time

from shapely import Point, box
from shapely.ops import unary_union

NM = 1000  # its units per micrometre
VIA = 4.0  # um, side of the via it builds for a port between two metals


def _key(k):
    return dict(Layer=k[0], Datatype=k[1])


def _dbu(x):
    return int(round(x * NM))


def files(case, folder, edge, edges):
    """edges: ports at the end of a feed ("edge") or the pair of metals of the case ("pair")."""
    metals = sorted(case.metals.values(), key=lambda m: m.z)
    entry = lambda kind, name, t, **k: dict(dict(Kind=kind, Name=name, ThicknessDbu=_dbu(t), Epsr=1, TanD=0, Mur=1, SigmaSm=0,
                                                 DrawingLayers=[], IsGroundReference=False), **k)
    # a stack from bottom to top where every metal has its own height: the dielectric is cut at both faces of each metal,
    # and the metal takes the place of the dielectric between them, which is what a planar solver does with its thickness
    bounds, z = [], 0.0
    for name, t, eps, tand, sigma in case.slabs:
        bounds.append((name, z, z + t, eps, tand, sigma))
        z += t
    rows, at, n = [entry("Conductor", "Backside", 1.0, SigmaSm=5.8e7, IsGroundReference=True)], 0.0, 0
    if case.backside == "open":
        rows.append(entry("Dielectric", "AirBelow", case.raw.get("circuitrf", {}).get("air_below", 200.0)))

    def fill(a, b):
        nonlocal n
        for name, lo, hi, eps, tand, sigma in bounds:
            t = min(b, hi) - max(a, lo)
            if t > 1e-3:
                n += 1
                rows.append(entry("Dielectric", f"{name}_{n}", t, Epsr=eps, TanD=tand, SigmaSm=sigma))

    for m in metals:
        fill(at, m.z)
        rows.append(entry("Conductor", m.name, m.t, SigmaSm=m.sigma, DrawingLayers=[_key(m.layer)]))
        at = m.z + m.t
    fill(at, z)
    rows.reverse()
    for v in case.vias.values():
        rows.append(entry("Via", v.name, 0, SigmaSm=v.sigma, DrawingLayers=[_key(v.layer)], Fill="Solid",
                          SpanFromLayer=v.lower, SpanToLayer=v.upper))
    layers = [dict(Key=_key(x.layer), Name=x.name, Color=dict(r=128, g=128, b=128, a=255), FillOpacity=0.35, ZOrder=k, Purpose="drawing")
              for k, x in enumerate([*metals, *case.vias.values()])]
    tech = dict(FormatVersion=1, Name=case.stack.stem, DefaultDisplayUnit="Um", DefaultSnapDbu=5, DefaultFlattenTolDbu=10,
                DefaultLabelHeightDbu=5000, DefaultViaPadDbu=8000, DefaultViaDrillDbu=_dbu(VIA), Layers=layers,
                Stackup=dict(Top="Open", Bottom="Ground", Layers=rows), DrcRules=[], Materials=[])
    ring = lambda r: [v for x, y in list(r.coords)[:-1] for v in (_dbu(x), _dbu(y))]
    shapes, extra, notes = [], [], []
    for p in case.ports:
        (xa, ya), (xb, yb) = p.line
        x, y, metal = (xa + xb) / 2, (ya + yb) / 2, case.metals[p.plus]
        if p.kind == "gap":  # its gap port is a cut in a strip, so the gap is closed with a strip
            (xc, yc), (xd, yd) = p.minus_line
            extra.append((metal, box(min(xa, xc) - 0.01, min(ya, yc) - 0.01, max(xb, xd) + 0.01, max(yb, yd) + 0.01)))
            u, v = (xc + xd) / 2 - x, (yc + yd) / 2 - y
            turn = ("R180" if u > 0 else "R0") if abs(u) > abs(v) else ("R270" if v > 0 else "R90")
            x, y = x + u / 2, y + v / 2
            notes.append(f"port {p.number}: gap closed with a strip and cut in its middle")
        label = dict({"$type": "Label"}, X=_dbu(x), Y=_dbu(y), Text=str(p.number), Height=5000, Rotation="R0", IsPort=True, Style="Regular",
                     PortLayer=_key(metal.layer), Layer=_key(metal.layer))
        if p.kind == "gap":
            label.update(PortKind="InternalDeltaGap", PortDirection=turn)
        elif edges == "pair":
            c = metal.shape.centroid  # a little inside the metal, away from its end
            step = VIA / 2 + 0.5
            horizontal = abs(xb - xa) >= abs(yb - ya)
            inside = next(((x + u, y + v) for u, v in (((0, step), (0, -step)) if horizontal else ((step, 0), (-step, 0)))
                           if metal.shape.buffer(1e-3).contains(Point(x + u, y + v))), (c.x, c.y))
            if p.minus != "backside":  # its port is a via of 4 um, which needs metal at both ends
                pad = box(inside[0] - VIA / 2 - 0.5, inside[1] - VIA / 2 - 0.5, inside[0] + VIA / 2 + 0.5, inside[1] + VIA / 2 + 0.5)
                for m in (case.metals[p.minus], metal):
                    if pad.difference(m.shape.buffer(1e-3)).area > 0.01:
                        extra.append((m, pad))
                        notes.append(f"port {p.number}: {m.name} made larger for the port via")
            label.update(X=_dbu(inside[0]), Y=_dbu(inside[1]), PortKind="Internal",
                         **({} if p.minus == "backside" else dict(PortReturnLevel=p.minus)))
        else:
            label.update(PortKind=edges)
        shapes.append(label)

    def parts(m):
        whole = unary_union([m.shape, *(pad for x, pad in extra if x is m)])
        return getattr(whole, "geoms", [whole])

    for x, polygons in [(m, parts(m)) for m in metals] + [(v, v.cuts) for v in case.vias.values()]:
        for p in polygons:
            shapes.append(dict({"$type": "Poly"}, Xy=ring(p.exterior), Layer=_key(x.layer),
                               **(dict(Holes=[ring(r) for r in p.interiors]) if len(p.interiors) else {})))
    grounds = {p.minus for p in case.ports if p.kind == "vertical"} - {p.plus for p in case.ports}  # a flat sheet is enough
    f = case.freqs
    setup = dict(FormatVersion=1, Name="model", LayoutRef="model/layout/model.clay", AnalysisKind="Planar",
                 Frequency=dict(StartExpr=repr(float(f[0])), StopExpr=repr(float(f[-1])), StepExpr="", NumPoints=len(f), Mode="PointCount",
                                Kind="Linear", StartUnit="GHz", StopUnit="GHz", StepUnit="Hz"),
                 DispersionCorrection=True, ThickMetalLayers=[m.name for m in metals if m.name not in grounds], ConductorThicknessCorrection=True, SimdFactor=True,
                 PlanarMesh=dict(Auto=True, CellsPerWavelength=20, EdgeMesh=True, MinCellsAcrossConductor=int(edge or 2)))
    for name, data in ((".cws", dict(FormatVersion=2, DefaultTechRef="tech/model.ctech", LibraryRefs=[], KnownFiles=[])),
                       ("tech/model.ctech", tech), ("model/.ccell", dict(FormatVersion=1, Parameters=[], IsTestBench=False, Terminals=[], NumPorts=0)),
                       ("model/layout/model.clay", dict(FormatVersion=1, DbuPerMicron=NM, DisplayUnit="Um", SnapDbu=5, AngleMode="AnyAngle", Shapes=shapes)),
                       ("model/em/model.cem", setup)):
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=1))
    return folder / "model/em/model.cem", notes


def run(case, out, edge=None, threads=4, **_):
    folder = out.parent / "circuitrf"
    cem, notes = files(case, folder, edge, case.raw.get("circuitrf", {}).get("ports", "pair"))
    start = time.time()
    with (folder / "log.txt").open("w") as log:  # written as it runs: a point can take minutes
        r = subprocess.run(["circuitrf", "em", str(cem), "-o", str(out), "--workspace", str(folder / ".cws")], stdout=log, stderr=log)
    text = (folder / "log.txt").read_text()
    if r.returncode or not out.exists():
        raise SystemExit(f"circuitRF failed: {text[-2500:]}")
    found = re.search(r"([\d ,.]+) unknowns", text)
    return dict(seconds=round(time.time() - start, 1), unknowns=found[1].strip() if found else None, mesh=dict(cells_across=int(edge or 2)), notes=notes)
