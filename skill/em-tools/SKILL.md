---
name: em-tools
description: Choose and run an electromagnetic solver for a chip passive (inductor, transformer, line, capacitor, coupling through silicon) from GDS, stack and ports to Touchstone. Use when S-parameters, L, R, Q, k or C of a layout are needed, when a sweep of many geometries would be too slow in Palace, or when a 2.5D result has to be checked against Palace or a measurement.
---

# em-tools

One case file (GDS, gds2palace stack, ports) and one command for mom25d, RustEMS, circuitRF and Palace. The README of the
repository has the tested accuracy of each tool; read its tables before trusting a number.

## Which tool

- Coil, transformer or line on SG13G2 or a similar flat stack, many variants: **mom25d**, mesh `normal`. Seconds to a minute.
- The variant that goes to layout, and any structure type not in the README tables: **Palace** with solid metal.
- MIM capacitor: the plate formula or Palace. No 2.5D tool here gets it right (mom25d is 28 % low on its finest mesh, RustEMS 95 %).
- Coupling between pads through the silicon: **mom25d**, within 3 % in C and 7 % in G of Palace from 0.1 to 1 GHz on one pair of pads.
- RustEMS: a second opinion on simple narrow coils and lines. It has given wrong answers without a warning.
- circuitRF: when its editor or its circuit simulator is wanted. Its field solver is much slower here.
- Metal that follows the topography, bumps, bond wires, thick 3D parts: Palace or openEMS, not a 2.5D tool.

## Run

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
