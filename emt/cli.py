"""emt: one case file, several EM solvers. Runs inside the image; bin/emt is the wrapper for the host."""
import argparse
import importlib
import json
import os
from pathlib import Path

import numpy as np

from . import case as cases
from . import net

TOOLS = {"mom25d": "mom25d_run", "rustems": "rustems_run", "circuitrf": "circuitrf_run", "palace": "palace_run"}

USES = {"mom25d": {"mesh", "edge", "cell", "sheets"}, "rustems": {"edge"}, "circuitrf": {"across"}, "palace": set()}


def describe(c):
    height = sum(s[1] for s in c.slabs)
    lines = [f"{c.path.stem}: cell {c.cell} of {c.gds.name}, stack {c.stack.name}, back {c.backside}, {height:.2f} um of dielectrics"]
    for m in sorted(c.metals.values(), key=lambda m: m.z):
        x0, y0, x1, y1 = m.shape.bounds
        lines.append(f"  metal {m.name:<12} z {m.z:8.2f} thickness {m.t:5.2f} sigma {m.sigma:9.3g}  {x1 - x0:.1f} x {y1 - y0:.1f} um")
    lines += [f"  via   {v.name:<12} {v.lower} to {v.upper}, {len(v.cuts)} shapes" for v in c.vias.values()]
    for p in c.ports:
        line = " to ".join(f"({x:.2f}, {y:.2f})" for x, y in p.line)
        lines.append(f"  port {p.number}: {p.kind}, plus {p.plus}, minus {p.minus}, {line}, {p.z0:g} ohm")
    return "\n".join(lines + [f"  note: {n}" for n in c.notes])


def show(c, out):
    ports = len(c.ports)
    files = []
    for name, path in c.raw.get("reference", {}).items():
        files.append((name, (c.path.parent / path).resolve()))
    files += [(p.stem, p) for p in sorted(out.glob(f"*.s{ports}p"))]
    files = [(a, b) for a, b in files if b.exists()]
    if not files:
        raise SystemExit("nothing solved yet and no reference in the case")
    files.sort(key=lambda x: x[0] not in c.raw.get("reference", {}) and x[0] != "palace")  # then Palace, before the 2.5D tools
    gaps = c.raw.get("kind", "inductor") != "line" and all(p.kind == "gap" for p in c.ports)
    pairs = c.raw.get("pairs", [[p.number] for p in c.ports] if gaps else [[1, 2]])
    points = c.raw.get("compare", [float(c.freqs[0])])
    text = net.table(files, c.raw.get("kind", "inductor"), pairs, points)
    (out / "compare.txt").write_text(text + "\n")
    return text


def main():
    p = argparse.ArgumentParser(prog="emt", description=__doc__)
    sub = p.add_subparsers(dest="do", required=True)
    for name, text in (("check", "read a case and print the model, solve nothing"), ("run", "solve a case with one or more tools"),
                       ("prepare", "write the Palace model and mesh, solve nothing"), ("import", "take the result of a Palace run made elsewhere"),
                       ("compare", "print the solved results beside the references")):
        s = sub.add_parser(name, help=text)
        s.add_argument("case")
        s.add_argument("--out", default="out")
        if name == "run":
            s.add_argument("--tool", default="mom25d", help="comma list of " + ", ".join(TOOLS))
            s.add_argument("--mesh", choices=("fast", "normal", "fine", "film"), help="mom25d only; film is for thin capacitors, a case can set it")
            s.add_argument("--edge", type=float, help="um: mom25d cell across the metal edge, RustEMS longest element")
            s.add_argument("--cell", type=float, help="um: mom25d cell inside the metal")
            s.add_argument("--sheets", type=int, help="mom25d sheets per thick metal")
            s.add_argument("--across", type=int, help="circuitRF cells across a conductor")
            s.add_argument("--points", type=int, help="number of frequencies, instead of the number in the case")
            s.add_argument("--tag", default="", help="added to the result name")
        if name == "import":
            s.add_argument("folder")
    a = p.parse_args()
    c = cases.load(a.case)
    out = Path(a.out).resolve() / c.path.stem
    out.mkdir(parents=True, exist_ok=True)
    print(describe(c))
    threads = int(os.environ.get("OMP_NUM_THREADS", "4"))
    if a.do == "run":
        if a.points:
            c.freqs = np.linspace(c.freqs[0], c.freqs[-1], a.points)
        given = {k: getattr(a, k) for k in sorted(set().union(*USES.values())) if getattr(a, k) is not None}
        for tool in a.tool.split(","):
            if tool not in TOOLS:
                raise SystemExit(f"unknown tool {tool}, known: {', '.join(TOOLS)}")
            if set(given) - USES[tool]:
                raise SystemExit(f"{tool} does not use --{', --'.join(sorted(set(given) - USES[tool]))}")
        for tool in a.tool.split(","):
            name = tool + (f"_{a.tag}" if a.tag else "")
            result = out / f"{name}.s{len(c.ports)}p"
            print(f"\n{name} ...", flush=True)
            info = importlib.import_module("." + TOOLS[tool], __package__).run(
                c, result, threads=threads, **given)
            info["commit"] = os.environ.get("EMT_" + tool.upper(), "unknown")
            (out / f"{name}.json").write_text(json.dumps(info, indent=1, default=str) + "\n")
            print(f"{name}: {json.dumps(info, default=str)}", flush=True)
    elif a.do == "prepare":
        from . import palace_run

        print("\nPalace model:", palace_run.prepare(c, out / f"palace.s{len(c.ports)}p"))
    elif a.do == "import":
        from . import palace_run

        palace_run.collect(c, a.folder, out / f"palace.s{len(c.ports)}p")
    if a.do in ("run", "compare", "import"):
        print(show(c, out))


if __name__ == "__main__":
    main()
