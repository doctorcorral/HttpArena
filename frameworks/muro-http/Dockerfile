FROM debian:bookworm-slim AS build

RUN apt-get -qq update && \
    apt-get -qy install --no-install-recommends build-essential pkg-config libssl-dev zlib1g-dev libdeflate-dev git ca-certificates && \
    rm -rf /var/lib/apt/lists/*

# muro-http at a pinned commit. Its emitted C (c/generated) is committed, so the
# build needs a C compiler and OpenSSL, not the muro compiler.
# examples/arena/arena.c is this entry's handler; `make c/muro-arena` builds it.
ARG MURO_HTTP_REF=6727eec85056d1860becc31d29cd798ec0a04797
RUN git init -q /src && cd /src && \
    git remote add origin https://github.com/murolang/muro-http.git && \
    git fetch -q --depth 1 origin ${MURO_HTTP_REF} && \
    git checkout -q FETCH_HEAD

WORKDIR /src
RUN make OPT="-O3" c/muro-arena && \
    (ldd c/muro-arena | grep -q libdeflate && echo LIBDEFLATE-LINKED || echo LIBDEFLATE-NOT-LINKED)

FROM debian:bookworm-slim
RUN apt-get -qq update && apt-get -qy install --no-install-recommends libssl3 zlib1g libdeflate0 && rm -rf /var/lib/apt/lists/*
COPY --from=build /src/c/muro-arena /server
EXPOSE 8080 8081 8082 8443
CMD ["/server"]
