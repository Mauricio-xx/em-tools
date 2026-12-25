---
name: em-tools
description: Choose and run an electromagnetic solver for a chip passive (inductor, transformer, line, capacitor, coupling through silicon) from GDS, stack and ports to Touchstone. Use when S-parameters, L, R, Q, k or C of a layout are needed, when a sweep of many geometries would be too slow in Palace, or when a 2.5D result has to be checked against Palace or a measurement.
---

# em-tools

One case file (GDS, gds2palace stack, ports) and one command for mom25d, RustEMS, circuitRF and Palace. The README of the
repository has the tested accuracy of each tool; read its tables before trusting a number.

## Which tool

- Coil, transformer or line on SG13G2 or a similar flat stack, many variants: **mom25d**, mesh `normal`, or `fine` for traces
  of a few um. Seconds to a minute.
- The variant that goes to layout, and any structure type not in the README tables: **Palace** with solid metal.
- MIM capacitor: the plate formula or Palace. No 2.5D tool gets it right through this kit (against the plate formula mom25d is 28 % low on its
  `film` mesh, RustEMS 95 %).
- Coupling between pads through the silicon: **mom25d**, within 4 % in C and 8 % in G of Palace from 0.1 to 1 GHz on one pair of pads.
- RustEMS: only a second opinion. It was right on a line and on a small two-turn coil, wrong without a warning on the 6 nH coil and
  the MIM, and it refused the transformer.
- circuitRF: when its editor or its circuit simulator is wanted. Right on a line, but about 40 s a frequency there and too slow for coils.
- Metal that follows the topography, bumps, bond wires, thick 3D parts: Palace or openEMS, not a 2.5D tool.

## Run

The commands run from the repository, two folders above the real path of this file:
`cd "$(dirname "$(readlink -f ~/.claude/skills/em-tools/SKILL.md)")/../.."`. Cases can be anywhere; give `--out` to keep results with them.

```
bin/emt check case.toml                      # always first: heights, vias and ports as the solvers will see them
bin/emt run case.toml                        # mom25d
bin/emt run case.toml --mesh fine --tag fine # second mesh
bin/emt run case.toml --tool rustems
bin/emt prepare case.toml                    # Palace model and mesh; solve it here or on another machine
bin/emt import case.toml FOLDER              # its port-S.csv back beside the others
bin/emt compare case.toml
```

Copy the nearest file of `cases/` to start. `EMT_CPUS` and `EMT_MEMORY` limit the container. Results go to `out/<case>/`.

## Rules

1. Read the output of `check`: a port on the wrong metal gives a plausible and wrong answer.
2. Run two meshes for every new kind of structure. If Q moves more than you can accept, the first one was not enough.
3. For a new process or structure type, compare one device with Palace before a sweep.
4. Compare R at the lowest frequency with length / (width x thickness x conductivity). Palace with hollow metal (`surface`) falls
   below it for narrow traces; use `solve_inside`.
5. Report tool, commit and mesh with each number. They are in `out/<case>/<tool>.json`.
