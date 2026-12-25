# em-tools

Open 2.5D electromagnetic tools for chip passives behind one command: GDS, stack and ports in, Touchstone out, with Palace and
measurements beside the result.

| Tool | Method | Version used here | Licence |
|---|---|---|---|
| [mom25d](https://github.com/Giannix00/mom25d) | method of moments, thick metal as sheets, conducting silicon | 849c3b2 | BSD-3-Clause |
| [RustEMS](https://github.com/lab-emi/RustEMS) | partial elements (tier `peec`) | a1258ca | Apache-2.0 |
| [circuitRF](https://github.com/potatobeanradio/circuitRF) | planar method of moments | 1.11.5 | MIT |
| [Palace](https://github.com/awslabs/palace) through [gds2palace](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2) | 3D finite elements | gds2palace 9a44f32 | Apache-2.0, GPL-3.0 |

Nothing of these projects is stored here. The Dockerfile fetches each one at a fixed commit. em-tools itself is GPL-3.0-or-later.

## Use

```
docker build -t em-tools .
sh cases/fetch.sh
bin/emt check cases/l6n2.toml
bin/emt run cases/l6n2.toml
bin/emt run cases/l6n2.toml --mesh fine --tag fine
```

`run` prints L, R, Q (or S21, or C) beside the references of the case and leaves the S-parameters in `out/`. The container has no
network and sees only the files of the case. `skill/em-tools` is a skill for Claude Code; link it into `~/.claude/skills`.

A case is a short file; `cases/` has one for every kind of port. Stacks are gds2palace XML files. The dielectrics must be flat:
a stack where the oxide follows the metal is refused.

## When 2.5D is enough

Use it for flat stacks and planar metal (coils, transformers, lines), when many variants have to be compared. Confirm the one
that goes to layout with Palace and solid metal. Use Palace or openEMS from the start for thin capacitors, bumps, bond wires,
metal that follows the topography, or a structure type that is not in the tables below.

## Tested accuracy

Every number below was run with this repository at the versions above. The limits were fixed before the first run: L within 5 % up to
half the resonance, peak Q within 15 %, resonance within 10 %, S21 within 0.1 dB plus 10 % of the loss, phase within 3 %, k within 0.03.

Coils and transformer. "Measured" is the reference where a measurement exists, otherwise Palace with solid metal. Differences are
against that reference, L at half the resonance. Times are for 4 cores.

| Case | Reference | Result | Time | L | Peak Q | Resonance |
|---|---|---|---|---|---|---|
| `l6n2`, 6 nH coil | measured: Q 15.96 at 4.8 GHz, resonance 11.06 GHz | Palace, author's run | | +1.9 % | -2 % | -2 % |
| | | mom25d normal | 8 s | +4.1 % | -2 % | -4 % |
| | | mom25d fine | 8 s | +5.4 % | -5 % | -6 % |
| | | mom25d fast | | +5.4 % | +7 % | -7 % |
| | | RustEMS | 21 s | **-21 %** | **-34 %** | **none found** |
| `l2n0`, 1.7 nH coil | measured: Q 23.5 at 9.0 GHz, resonance 25.5 GHz | mom25d normal | 5 s | +5.2 % | -4 % | -5 % |
| | | mom25d fine | 4 s | +5.4 % | -8 % | -5 % |
| | | mom25d fast | 2 s | +7.5 % | +14 % | -8 % |
| | | RustEMS | 15 s | +2.4 % | -3 % | -2 % |
| `transformer`, 2.5 um traces | Palace, author's run: Q 9.6 and 9.6, resonance 48.4 GHz | mom25d normal | 3 s | +1.1, +1.5 % | **+15, +18 %** | +4 % |
| | | mom25d fine | 4 s | +0.9, +0.8 % | +8, +9 % | +3 % |
| | | mom25d fast | 1 s | +2.1, +3.4 % | **+27, +25 %** | -1 % |
| | | RustEMS | | refused | | |

With the `fine` mesh mom25d is 0.4 % over the 5 % limit in L on both measured coils, and on `l2n0` the normal mesh is 0.2 % over it. Coupling k of the transformer is within 0.015 on every mesh. On narrow traces use `fine`.

Line, `line880`, 880 um of TopMetal2 over Metal1, against the measurement:

| Result | Time | S21 at 10, 30, 60 GHz | Phase at 10, 30, 60 GHz |
|---|---|---|---|
| measured | | -0.28, -0.35, -0.66 dB | -20.3, -59.6, -118.6 deg |
| Palace, reference suite | | -0.24, -0.34, -0.51 dB | -20.4, -60.2, -119.4 deg |
| mom25d normal | 2 s | -0.25, -0.31, -0.55 dB | -20.8, -61.5, -122.2 deg |
| RustEMS | 10 s | -0.25, -0.35, -0.58 dB | -20.6, -60.7, -120.3 deg |

Coupling through the silicon, `silicon`: two 100 x 100 um Metal1 pads 100 um apart, between the pads. No measurement, only two
methods against each other:

| Result | Time | C at 0.1, 0.2, 1 GHz | G at 0.1, 0.2, 1 GHz |
|---|---|---|---|
| Palace, solid metal | 40 s | 173, 123, 31.1 fF | 42.4, 112, 256 uS |
| mom25d normal | 24 s | 168, 122, 30.6 fF | 39.6, 108, 254 uS |
| mom25d fine | 2 s | 168, 122, 30.4 fF | 39.4, 107, 253 uS |
| RustEMS | 1 s | 192, 137, 34.6 fF | 46.4, 124, 289 uS |

MIM capacitor, `mim`, 30 x 15 um. The plate formula gives 672 fF. **None of the 2.5D tools is usable here.**

| Result | Time | C at 1 GHz |
|---|---|---|
| Palace, solid metal | 40 s | 714 fF |
| mom25d, `film` mesh | 14 s | 486 fF |
| mom25d fast | 1 s | 417 fF |
| RustEMS | 1 s | 36 fF |

circuitRF did not finish one frequency of `l6n2` in 15 minutes on 4 cores (14,902 unknowns, vector factor on), where mom25d needs
8 s for the whole sweep. @@CRF@@

## Known problems

- Every solver here, Palace included, gives 30 to 40 % less capacitance to ground than measured on `l6n2` and `l2n0`, so that
  number does not say which tool is better.
- RustEMS gave wrong results without a warning on `l6n2` and `mim`, and refused the transformer (disconnected metal).
- Palace with hollow metal (`metal = "surface"`) gives too little resistance on narrow traces. The cases use solid metal.
- `line880` at 60 GHz: mom25d is 3.0 % off in phase with the normal mesh, on the limit.

## Data

The cases `l6n2`, `l2n0`, `line880` and `transformer` are downloaded by `cases/fetch.sh` from their public repositories at fixed commits and
checked by SHA-256; they keep their own licences. `mim` and `silicon` are drawn by the scripts beside them.


