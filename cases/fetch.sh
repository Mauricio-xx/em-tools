#!/bin/sh
# Downloads the open layouts and measurements, each from a fixed commit. They keep their own licences:
# l2n0 and line880: IHP Open PDK, Apache-2.0. l6n2 and transformer: gds2palace (V. Muehlhaus, IHP), GPL-3.0-or-later.
# Most layouts and measurements come through em-reference-suite, whose MIT licence covers only its own tooling.
set -e
cd "$(dirname "$0")"
SUITE=https://raw.githubusercontent.com/milanofthe/em-reference-suite/729a8092e869c6caa25da0079a276b342f7c8450/cases
G2P=https://raw.githubusercontent.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/9a44f325b40f3159c34cc731cf83dbcd63e1b04d/more_examples/measured_vs_simulated/more_accurate_models_L6n2_v5
get() {
    mkdir -p "$(dirname "$1")"
    if [ -f "$1" ] && echo "$3  $1" | sha256sum -c --status; then return; fi
    curl -fsSL "$2" -o "$1.part"
    echo "$3  $1.part" | sha256sum -c --quiet
    mv "$1.part" "$1"
}
get fetched/l2n0/layout.gds $SUITE/ihp_sg13g2_l2n0/layout.gds 4a8adee639a25b27023f093a1941e244ef93217a068219947b923cb32db72016
get fetched/l2n0/die_x2y7.s2p $SUITE/ihp_sg13g2_l2n0/measured/die_x2y7.s2p 4a1febb9a4f2d0054c63ee800e57b2114bce8e44db642cf5b6ccb5f6c0739721
get fetched/l2n0/die_x5y8.s2p $SUITE/ihp_sg13g2_l2n0/measured/die_x5y8.s2p 34ba71b0986d30a0941b3b50f38a7e8b2dec363ff1ba9f4e777dfc02e232f944
get fetched/l6n2/layout.gds $SUITE/ihp_sg13g2_l6n2/layout.gds 30dd46f38e30a7cf1677076be2a0b64049bdadbe9da82d7235891481555f3ddd
get fetched/l6n2/ihp.s2p $SUITE/ihp_sg13g2_l6n2/measured/ihp.s2p cbfb4cfcd777ca9f958de4f1db7d43caeee2ab18dc9523f8b9350fa3ecc274cd
get fetched/line880/layout.gds $SUITE/ihp_sg13g2_line880/layout.gds 3c99d0ab1bc728596e2382e130fe20aa90de7843f5c5808ad405220c85089d48
get fetched/line880/ihp.s2p $SUITE/ihp_sg13g2_line880/measured/ihp.s2p 592ff1c9a872b055dfe9813eeeea6e8d959e1d49042b74929833d59ba50f6545
get fetched/line880/reference.s2p $SUITE/ihp_sg13g2_line880/references/palace/reference.s2p 794196c71284389a9fbb1e5f5494f7bd074dac589fcb838c2bc9888f9c4a5264
get fetched/transformer/layout.gds $SUITE/ihp_sg13g2_transformer/layout.gds 371d86c7144c092801b20fad1f3925db5a8d35f921c9ee3bd8a92fe40353ce1b
get fetched/transformer/palace.s5p $G2P/../../mesh_convergence/mesh_convergence_transformer/results/snp/transformer_skin_mesh1.s5p 98cf46988abf5d75d39f8780fb60516a6cfa58eadeba95b4d3937e27586f7dff
get fetched/l6n2/palace_planar.s2p $G2P/results/L6n2_with_ports_2um_mergecorrection_filled.s2p 935091f3fc118080cd8b594993aef8fb2d3665340c446587f98a335d7641c363
get fetched/l6n2/palace.s2p $G2P/results/L6n2_with_ports_2um_passi3D.s2p 99efcaedd4484986c2e7e6545eb13d02a105f3ff5bcef40725988e36a5b17603
