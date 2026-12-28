#!/usr/bin/env python3
"""Patch the Linux server so the startup fork calls pin_fork.

The stub is written into the zero padding of the executable segment,
after .fini and before the read-only segment at 0x48000. The 5-byte
call at the existing fork site is retargeted. No byte before that call
changes length, so the hot LF chain stays at its pass 58 address.
"""
import struct
import sys
from pathlib import Path

CALL_OFF = 0x9F84
CALL_OLD = bytes.fromhex("e807f1ffff")
CHAIN_OFF = 0x14DEF
CHAIN_LEN = 0x61
STUB_VMA = 0x47470
RX_VADDR = 0x9000
NEXT_VMA = 0x48000

def phdrs(buf):
    phoff = struct.unpack_from("<Q", buf, 32)[0]
    entsize = struct.unpack_from("<H", buf, 54)[0]
    count = struct.unpack_from("<H", buf, 56)[0]
    out = []
    for i in range(count):
        off = phoff + i * entsize
        p_type, p_flags = struct.unpack_from("<II", buf, off)
        p_offset, p_vaddr, p_paddr, p_filesz, p_memsz, p_align = struct.unpack_from(
            "<QQQQQQ", buf, off + 8
        )
        out.append((off, p_type, p_flags, p_offset, p_vaddr, p_filesz, p_memsz, p_align))
    return out


def main():
    if len(sys.argv) != 3:
        raise SystemExit("usage: pin-workers.py <server> <pin-fork.bin>")
    path = Path(sys.argv[1])
    stub = Path(sys.argv[2]).read_bytes()
    if not stub or len(stub) > NEXT_VMA - STUB_VMA:
        raise SystemExit(f"stub length {len(stub)} does not fit")
    buf = bytearray(path.read_bytes())
    if buf[CALL_OFF : CALL_OFF + 5] != CALL_OLD:
        raise SystemExit(f"fork call site is {buf[CALL_OFF:CALL_OFF+5].hex()}, expected {CALL_OLD.hex()}")
    if STUB_VMA + len(stub) > NEXT_VMA:
        raise SystemExit("stub overlaps the next segment")
    chain = bytes(buf[CHAIN_OFF : CHAIN_OFF + CHAIN_LEN])
    rel = STUB_VMA - (CALL_OFF + 5)
    buf[CALL_OFF : CALL_OFF + 5] = bytes([0xE8]) + (rel & 0xFFFFFFFF).to_bytes(4, "little")
    buf[STUB_VMA : STUB_VMA + len(stub)] = stub
    new_end = STUB_VMA + len(stub)
    new_size = new_end - RX_VADDR
    found = False
    for off, p_type, p_flags, p_offset, p_vaddr, p_filesz, p_memsz, p_align in phdrs(buf):
        if p_type == 1 and p_vaddr == RX_VADDR:
            if p_flags != 5 or p_offset != RX_VADDR:
                raise SystemExit("executable segment is not the pass 58 RX load")
            struct.pack_into("<Q", buf, off + 32, new_size)
            struct.pack_into("<Q", buf, off + 40, new_size)
            found = True
            break
    if not found:
        raise SystemExit("executable segment not found")
    if bytes(buf[CHAIN_OFF : CHAIN_OFF + CHAIN_LEN]) != chain:
        raise SystemExit("chain bytes changed")
    if buf[CALL_OFF] != 0xE8:
        raise SystemExit("call opcode missing")
    path.write_bytes(buf)
    print(f"patched {path} stub={len(stub)} bytes at {STUB_VMA:#x} filesz={new_size:#x}")


if __name__ == "__main__":
    main()
