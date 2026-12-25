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

@@TABLES@@

circuitRF did not finish one frequency of `l6n2` in 15 minutes or of `l2n0` in 10, and refuses `transformer` in 16 GB
(30,031 unknowns). In our set-up a port across a gap read as a short, so em-tools does not offer that port for circuitRF.

## Known problems

- On `l6n2` and `l2n0` the capacitance to ground is @@CGND@@ below the measurement with every solver run. Most of it comes from
  the small ideal ground plate drawn in these cases: the
  [study of the author](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/tree/main/more_examples/measured_vs_simulated/more_accurate_models_L6n2_v5)
  goes from 39 % to 13 % with a ground as large as the test frame. Draw the real ground if you need this number.
- RustEMS gave wrong results without a warning on `l6n2` and `mim`, and refuses `transformer` as disconnected metal.
- Palace with hollow metal (`metal = "surface"`) gives too little resistance on narrow traces. The cases use solid metal.

## Data

`cases/fetch.sh` downloads layouts, measurements and reference results at fixed commits and checks their SHA-256. They keep their
licences:

- `l2n0`, `line880`: layouts and measurements of the IHP Open PDK, Apache-2.0.
- `l6n2`, `transformer`: layouts, measurement and Palace results by Volker Muehlhaus and IHP in gds2palace, GPL-3.0-or-later.
- Most of these files come through [em-reference-suite](https://github.com/milanofthe/em-reference-suite). Its MIT licence covers
  its own tooling, not the data.
- `mim` and `silicon` are drawn by the scripts beside them.
