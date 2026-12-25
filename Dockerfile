# Every tool at a fixed commit, Python packages at the versions of constraints.txt. Nothing of them is stored in this repository.
ARG MOM25D=849c3b2c22d3f3167e91b6b7fef3dd0841be4c03
ARG RUSTEMS=a1258ca95d357337c5c290105bb96103d2726b0a
ARG GDS2PALACE=9a44f325b40f3159c34cc731cf83dbcd63e1b04d

FROM rust:1.100-slim-bookworm AS rustems
ARG RUSTEMS
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates pkg-config && rm -rf /var/lib/apt/lists/*
RUN git init -q /src && cd /src && git fetch -q --depth 1 https://github.com/lab-emi/RustEMS.git $RUSTEMS && git checkout -q FETCH_HEAD \
 && rm -f rust-toolchain.toml && cargo build --locked --release --bin rustems -j 4 && cp target/release/rustems /usr/local/bin/

FROM python:3.12-slim-bookworm AS base
ARG MOM25D
ARG GDS2PALACE
ARG RUSTEMS
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates openssh-client libgl1 libglu1-mesa libgomp1 libxrender1 \
    libxcursor1 libxft2 libxinerama1 libxi6 libx11-6 libgfortran5 curl libicu72 libfontconfig1 libatomic1 && rm -rf /var/lib/apt/lists/*
COPY constraints.txt /opt/constraints.txt
RUN set -e; get() { git init -q /opt/$1 && cd /opt/$1 && git fetch -q --depth 1 $2 $3 && git checkout -q FETCH_HEAD; }; \
    get mom25d https://github.com/Giannix00/mom25d.git $MOM25D; \
    get gds2palace https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2.git $GDS2PALACE; \
    pip install --no-cache-dir -c /opt/constraints.txt "/opt/mom25d/Engine[fast,chip]" "/opt/gds2palace[palace]" gdstk scikit-rf shapely; \
    rm -rf /opt/gds2palace
ARG CIRCUITRF=1.11.5
ARG CIRCUITRF_SHA=de0acc253b14ceb619961515807ad9e0bac2f03727c1e373bcfd64441742540e
RUN cd /tmp && curl -fsSLo c.tar.gz https://github.com/potatobeanradio/circuitRF/releases/download/$CIRCUITRF/circuitRF-$CIRCUITRF-linux-x64.tar.gz \
 && echo "$CIRCUITRF_SHA  c.tar.gz" | sha256sum -c && tar xzf c.tar.gz -C /opt && rm c.tar.gz \
 && ln -s /opt/circuitRF-$CIRCUITRF/app-$CIRCUITRF/circuitRF /usr/local/bin/circuitrf
FROM base
ARG MOM25D
ARG GDS2PALACE
ARG RUSTEMS
ARG CIRCUITRF=1.11.5
COPY --from=rustems /usr/local/bin/rustems /usr/local/bin/rustems
COPY emt /opt/em-tools/emt
ENV PYTHONPATH=/opt/em-tools HOME=/tmp NUMBA_CACHE_DIR=/cache/numba PYTHONDONTWRITEBYTECODE=1 \
    EMT_MOM25D=$MOM25D EMT_RUSTEMS=$RUSTEMS EMT_PALACE="palace-solver 0.20.0.post2, gds2palace $GDS2PALACE" EMT_CIRCUITRF=$CIRCUITRF
ENTRYPOINT ["python", "-m", "emt.cli"]
