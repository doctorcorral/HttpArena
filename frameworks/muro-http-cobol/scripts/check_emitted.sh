#!/bin/sh
# Verify that core/htcpcp.cob is byte-identical to fresh Muro COBOL emitter
# output from muro/htcpcp.muro. Exits non-zero if a single byte differs.
# MURO_ROOT points to a murolang/muro checkout (default: ../muro).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
MURO_ROOT=${MURO_ROOT:-"$ROOT/../muro"}
if [ ! -d "$MURO_ROOT" ]; then
    echo "check_emitted: MURO_ROOT not found: $MURO_ROOT" >&2
    exit 2
fi
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
cp "$ROOT/muro/htcpcp.muro" "$TMP/htcpcp.muro"
(
    cd "$MURO_ROOT"
    mix muro.check "$TMP/htcpcp.muro"
    mix muro.emit "$TMP/htcpcp.muro" --backend cobol
)
if cmp -s "$TMP/htcpcp.cob" "$ROOT/core/htcpcp.cob"; then
    echo "check_emitted: PASS (core/htcpcp.cob is byte-identical to fresh muro emit output)"
else
    echo "check_emitted: FAIL (core/htcpcp.cob differs from fresh muro emit output)" >&2
    cmp "$TMP/htcpcp.cob" "$ROOT/core/htcpcp.cob" >&2 || true
    exit 1
fi
