#!/bin/sh
# Build the server for this machine.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
mkdir -p "$ROOT/build"
OS=$(uname -s)
ARCH=$(uname -m)
if [ "$OS" = "Linux" ]; then
    ARCH_FLAG=""
    case "$ARCH" in aarch64|arm64) ARCH_FLAG="-D ARM64" ;; esac
    cobc -x -free -O2 -fstatic-call -D LINUX $ARCH_FLAG \
        -o "$ROOT/build/server" "$ROOT/host/server.cob" "$ROOT/core/htcpcp.cob"
else
    cobc -x -free -O2 -fstatic-call \
        -o "$ROOT/build/server" "$ROOT/host/server.cob" "$ROOT/host/sys.c" "$ROOT/core/htcpcp.cob"
fi
echo "wrote $ROOT/build/server"
