# em-tools

Open 2.5D electromagnetic tools for chip passives behind one command: GDS, stack and ports in, Touchstone out, with Palace and
measurements beside the result.

| Tool | Method | Version used here | Licence |
|---|---|---|---|
| [mom25d](https://github.com/Giannix00/mom25d) | method of moments, thick metal as sheets, conducting silicon | 849c3b2 | BSD-3-Clause |
| [RustEMS](https://github.com/lab-emi/RustEMS) | partial elements (tier `peec`) | a1258ca | Apache-2.0 |
| [circuitRF](https://github.com/potatobeanradio/circuitRF) | planar method of moments | 1.11.5 | MIT |
| [Palace](https://github.com/awslabs/palace) through [gds2palace](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2) | 3D finite elements | 0.20.0, gds2palace 9a44f32 | Apache-2.0, GPL-3.0 |

Nothing of these projects is stored here. The Dockerfile fetches each one at a fixed commit, and
`constraints.txt` fixes the Python packages. em-tools itself is GPL-3.0-or-later.

## Use

Needs Docker, Python 3.11 or newer and x86-64 Linux. The image is about 2 GB.

```
docker build -t em-tools .
sh cases/fetch.sh
bin/emt check cases/l6n2.toml
bin/emt run cases/l6n2.toml
bin/emt run cases/l6n2.toml --mesh fine --tag fine
```

`run` prints L, R, Q (or S21, or C) beside the references of the case and leaves the S-parameters in `out/`. The container has no
network and sees only the files of the case. `skill/em-tools` is a skill for Claude Code; link it with
`ln -s "$PWD/skill/em-tools" ~/.claude/skills/em-tools`.

A case is a short file; `cases/` has one for every kind of port. Stacks are gds2palace XML files. The dielectrics must be flat:
a stack where the oxide follows the metal is refused.

## When 2.5D is enough

Use it for flat stacks and planar metal (coils, transformers, lines), when many variants have to be compared. Confirm the one
that goes to layout with Palace and solid metal. Use Palace or openEMS from the start for thin capacitors, bumps, bond wires,
metal that follows the topography, or a structure type that is not in the tables below.

## Tested accuracy

Every row was run with this repository at the versions above on 4 cores, except the Palace rows marked as somebody else's run. The
limits were fixed before the first run: L within 5 % up to half the resonance, peak Q within 15 %, resonance within 10 %, S21 within
0.1 dB plus 10 % of the loss, phase within 3 %, k within 0.03. **Bold** is outside its limit.

Coils and transformer. L is read at half the resonance.

| Case and reference | Result | Time | L | Peak Q | Resonance |
|---|---|---|---|---|---|
| `l6n2`, coil, against the measurement: Q 15.96 at 4.8 GHz, resonance 11.1 GHz | Palace, author's run, flat stack as here | | **+7.9 %** | -6.3 % | -9.4 % |
| | Palace, author's run, real passivation | | +1.9 % | -2.2 % | -2.1 % |
| | Palace, this kit, flat stack, `EMT_MEMORY=30g` | 534 s | **+7.3 %** | -5.3 % | -9.2 % |
| | mom25d normal | 5 s | +4.1 % | -2.2 % | -4.3 % |
| | mom25d fine | 11 s | **+5.4 %** | -5.0 % | -5.9 % |
| | mom25d fast | 3 s | **+5.4 %** | +6.6 % | -6.7 % |
| | RustEMS | 15 s | **-21.5 %** | **-33.7 %** | **none found** |
| `l2n0`, coil, against the measurement: Q 23.5 at 9.0 GHz, resonance 25.5 GHz | mom25d normal | 4 s | **+5.2 %** | -3.8 % | -4.8 % |
| | mom25d fine | 5 s | **+5.4 %** | -8.3 % | -5.1 % |
| | mom25d fast | 2 s | **+7.5 %** | +13.6 % | -7.6 % |
| | RustEMS | 11 s | +2.4 % | -3.3 % | -1.9 % |
| `transformer`, 2.5 um traces, against Palace (author's run): Q 9.6 and 9.6, resonance 48.4 GHz | mom25d normal | 2 s | +0.7, +0.9 % | **+15.3, +17.5 %** | +4.0, +4.0 % |
| | mom25d fine | 4 s | +0.9, +0.8 % | +8.3, +9.4 % | +3.0, +3.0 % |
| | mom25d fast | 1 s | +1.6, +2.8 % | **+27.0, +24.7 %** | -0.7, -0.7 % |
| | RustEMS | | refused | | |

The coupling k of the transformer is within 0.016 up to 30 GHz on every mesh. A flat stack leaves out the valleys of the
passivation between the traces, which is worth several percent in L and resonance on `l6n2`: compare the two Palace
runs of the author. On the same flat stack mom25d reads about 3 % less L than Palace, so part of its better agreement with the
measurement there is two errors that cancel.

Line, `line880`, 880 um of TopMetal2 over Metal1, against the measurement:

| Result | Time | S21 at 10, 30, 60 GHz | Phase at 10, 30, 60 GHz | Largest phase error, 2 to 60 GHz |
|---|---|---|---|---|
| measured | | -0.28, -0.35, -0.66 dB | -20.3, -59.6, -118.6 deg | |
| Palace, reference suite's run | | -0.24, -0.34, -0.51 dB | -20.4, -60.2, -119.4 deg | 1.6 % |
| mom25d normal | 3 s | -0.25, -0.31, -0.55 dB | -20.8, -61.5, -122.2 deg | **3.8 %** |
| mom25d fine | 3 s | -0.25, -0.32, -0.57 dB | -20.9, -61.7, -122.6 deg | **4.1 %** |
| mom25d fast | 2 s | -0.22, -0.32, -0.62 dB | -20.9, -62.1, -123.1 deg | **4.6 %** |
| RustEMS | 7 s | -0.25, -0.35, -0.58 dB | -20.5, -60.6, -120.3 deg | 2.3 % |
| circuitRF, only 2 and 60 GHz | 85 s | -, -, -0.50 dB | -, -, -121.8 deg | 2.7 % |

S21 is within its limit in these rows from 2 to 60 GHz. S11 at 60 GHz reads 5 dB above the measurement with mom25d and Palace and
10 dB above with RustEMS, all below -22 dB.

Coupling through the silicon, `silicon`: two 100 x 100 um Metal1 pads 100 um apart. There is no measurement, only methods
against each other, so no limit applies:

| Result | Time | C at 0.1, 0.2, 1 GHz | G at 0.1, 0.2, 1 GHz | Against Palace |
|---|---|---|---|---|
| Palace, this kit | 33 s | 173, 123, 31.1 fF | 42.4, 112.5, 256 uS | |
| mom25d normal | 2 s | 167, 121, 30.3 fF | 39.2, 106.8, 253 uS | C -1 to -3 %, G -1 to -8 % |
| mom25d fine | 2 s | 168, 122, 30.4 fF | 39.4, 107.2, 253 uS | C -1 to -3 %, G -1 to -7 % |
| RustEMS | 1 s | 192, 137, 34.7 fF | 46.4, 124.0, 289 uS | C +11 to +12 %, G +9 to +13 % |

With `backside = "ground"` added to the case, mom25d stays within 5 % of Palace in C and 6 % in G.

MIM capacitor, `mim`, 30 x 15 um, at 1 GHz. The plate formula gives 672 fF. Palace was run on one mesh only. **No 2.5D tool
gives a usable value here:**

| Result | Time | C |
|---|---|---|
| Palace, this kit | 36 s | 714 fF |
| mom25d, `film` mesh | 4 s | 486 fF |
| mom25d fast | 2 s | 417 fF |
| RustEMS | 1 s | 36 fF |

circuitRF agrees on the line at about 40 s a frequency. It did not finish one frequency of `l6n2` in 15 minutes or of `l2n0` in 10,
and refused `transformer` in 16 GB (30,031 unknowns). Our machine was shared and busy, so take the times as an order of magnitude.
em-tools does not offer a port across a gap for circuitRF: ours read as a short.

These are results of each tool **through the adapters of this repository**. The failures of RustEMS and circuitRF have not been
reviewed by their authors, and a better set-up may exist; corrections are welcome.

## Known problems

- On `l6n2` and `l2n0` the capacitance to ground is 20 to 45 % below the measurement with every solver run. Most of it comes from
  the small ideal ground plate drawn in these cases: the
  [study of the author](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/tree/main/more_examples/measured_vs_simulated/more_accurate_models_L6n2_v5)
  goes from 39 % to 13 % with a ground as large as the test frame. Draw the real ground if you need this number.
- RustEMS through this adapter is far from the reference on `l6n2` and `mim` without a warning, and refuses `transformer` as
  disconnected metal. We have not found out why. Its documentation lists MIM capacitors as supported, so our set-up may be the cause.
- mom25d is over the L limit on `l2n0` and over the phase limit on `line880` with every mesh; a finer mesh does not help.
- Palace with hollow metal (`metal = "surface"`) gives too little resistance on narrow traces. The cases use solid metal.

## Data

`cases/fetch.sh` downloads layouts, measurements and reference results at fixed commits and checks their SHA-256. They keep their
licences:

- `l2n0`, `line880`: layouts and measurements of the IHP Open PDK, Apache-2.0.
- `l6n2`, `transformer`: layouts, measurement and Palace results by Volker Muehlhaus and IHP in gds2palace, GPL-3.0-or-later.
- Most of these files come through [em-reference-suite](https://github.com/milanofthe/em-reference-suite). Its MIT licence covers
  its own tooling, not the data.
- `mim` and `silicon` are drawn by the scripts beside them.
