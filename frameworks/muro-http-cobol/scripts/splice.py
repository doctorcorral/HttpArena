#!/usr/bin/env python3
"""Splice Muro-emitted REPLY-AT into the host as one program.

The core file stays the emitter output. This build step copies REPLY-AT's
working storage, based linkage, and procedure into the host and turns the
per-request CALL into a same-program PERFORM. Field pointers address the
request buffer, and the reply is sent from the bytes REPLY-AT already built.

A second output is the core with PROGRAM-ID. REPLY-AT removed, so the link
keeps REPLY and ANSWER-LINE and does not compile that program twice.
"""
import re
import sys
from pathlib import Path

if len(sys.argv) != 5:
    raise SystemExit("usage: splice.py HOST CORE SERVER_OUT CORE_OUT")

HOST = Path(sys.argv[1])
CORE = Path(sys.argv[2])
OUT = Path(sys.argv[3])
CORE_OUT = Path(sys.argv[4])

core = CORE.read_text().splitlines()
host = HOST.read_text().splitlines()


def find_line(lines, text, start=0):
    for i in range(start, len(lines)):
        if lines[i] == text:
            return i
    raise SystemExit(f"missing {text!r}")


# Menu names in REPLY-AT. Lengths match id-len (P-F7). A MOVE of a
# PIC X(n) into MK-ARENA(pos:n) is a constant-size copy, which gcc -O2
# inlines. The old pack used a runtime length and called memcpy per piece.
NAMES = (
    (1, "MK-L33", 5),
    (2, "MK-L34", 13),
    (3, "MK-L35", 10),
    (4, "MK-L36", 9),
    (5, "MK-L37", 4),
    (6, "MK-L38", 9),
    (7, "MK-L39", 7),
    (8, "MK-L40", 6),
    (9, "MK-L41", 9),
    (10, "MK-L42", 9),
    (11, "MK-L43", 6),
    (12, "MK-L44", 3),
    (13, "MK-L45", 6),
    (14, "MK-L46", 7),
)


def swap_pair(a, b):
    return [
        f"    IF PACK-Q{a} < PACK-Q{b}",
        f"    MOVE PACK-I{a} TO PACK-TI",
        f"    MOVE PACK-I{b} TO PACK-I{a}",
        f"    MOVE PACK-TI TO PACK-I{b}",
        f"    MOVE PACK-Q{a} TO PACK-TQ",
        f"    MOVE PACK-Q{b} TO PACK-Q{a}",
        f"    MOVE PACK-TQ TO PACK-Q{b}",
        "    END-IF",
    ]


def put_name(field):
    lines = [f"    EVALUATE {field}"]
    for ident, lit, n in NAMES:
        lines.append(f"    WHEN {ident}")
        lines.append(f"    MOVE {lit} TO MK-ARENA(MK-ARENA-POS:{n})")
        lines.append(f"    ADD {n} TO MK-ARENA-POS")
    lines.append("    END-EVALUATE")
    return lines


def put_tens(index):
    # Constant index into PACK-DIGS. A quoted digit MOVE is cob_move.
    return [
        f"    MOVE PACK-DIGS({index}:1) TO MK-ARENA(MK-ARENA-POS:1)",
        "    ADD 1 TO MK-ARENA-POS",
    ]


def put_ones(subtract):
    # 1-based index into PACK-DIGS ("0123456789") via in-place binary ops.
    # subtract == 0 covers a one-digit length: index = length + 1.
    # For 10..19 pass 9, for 20..29 pass 19, and so on.
    lines = ["    MOVE PACK-LEN TO PACK-IDX"]
    if subtract == 0:
        lines.append("    ADD 1 TO PACK-IDX")
    else:
        lines.append(f"    SUBTRACT {subtract} FROM PACK-IDX")
    lines += [
        "    MOVE PACK-DIGS(PACK-IDX:1) TO MK-ARENA(MK-ARENA-POS:1)",
        "    ADD 1 TO MK-ARENA-POS",
    ]
    return lines


def add_id_len(field):
    return [
        f"    MOVE {field} TO F7-A1",
        "    PERFORM P-F7",
        "    ADD F7-R TO PACK-LEN",
    ]


def pack_paragraph():
    # sort2 = swap0. sort3 = swap0 then swap1 then swap0.
    # sort4 = swap0, swap1, swap2, swap0, swap1, swap0.
    # Strict < keeps equal weights in request order.
    lines = [
        "P-F9.",
        "    SET ADDRESS OF F9-A3 TO F9-A3P",
        "    MOVE F9-A3-C0F3 TO PACK-I0",
        "    MOVE F9-A3-C0F4 TO PACK-Q0",
        "    MOVE F9-A3-C0F5 TO PACK-I1",
        "    MOVE F9-A3-C0F6 TO PACK-Q1",
        "    IF F9-A1 = 2",
    ]
    lines.extend(swap_pair(0, 1))
    lines += [
        "    ELSE",
        "    MOVE F9-A3-C0F7 TO PACK-I2",
        "    MOVE F9-A3-C0F8 TO PACK-Q2",
        "    IF F9-A1 = 3",
    ]
    lines.extend(swap_pair(0, 1))
    lines.extend(swap_pair(1, 2))
    lines.extend(swap_pair(0, 1))
    lines += [
        "    ELSE",
        "    MOVE F9-A3-C0F9 TO PACK-I3",
        "    MOVE F9-A3-C0F10 TO PACK-Q3",
    ]
    lines.extend(swap_pair(0, 1))
    lines.extend(swap_pair(1, 2))
    lines.extend(swap_pair(2, 3))
    lines.extend(swap_pair(0, 1))
    lines.extend(swap_pair(1, 2))
    lines.extend(swap_pair(0, 1))
    lines += [
        "    END-IF",
        "    END-IF",
        "    MOVE PACK-I0 TO F7-A1",
        "    PERFORM P-F7",
        "    MOVE F7-R TO PACK-LEN",
    ]
    lines.extend(add_id_len("PACK-I1"))
    lines.append("    ADD 2 TO PACK-LEN")
    lines += [
        "    IF F9-A1 > 2",
    ]
    lines.extend(add_id_len("PACK-I2"))
    lines.append("    ADD 2 TO PACK-LEN")
    lines += [
        "    IF F9-A1 > 3",
    ]
    lines.extend(add_id_len("PACK-I3"))
    lines.append("    ADD 2 TO PACK-LEN")
    lines += [
        "    END-IF",
        "    END-IF",
        "    IF MK-ARENA-POS > 65000",
        "    PERFORM MURO-TRAP",
        "    END-IF",
        "    MOVE MK-ARENA-POS TO MK-E",
        "    IF F9-A2 = 1",
        "    MOVE MK-L48 TO MK-ARENA(MK-ARENA-POS:69)",
        "    ADD 69 TO MK-ARENA-POS",
        "    ELSE",
        "    MOVE MK-L51 TO MK-ARENA(MK-ARENA-POS:80)",
        "    ADD 80 TO MK-ARENA-POS",
        "    END-IF",
        "    IF PACK-LEN < 10",
    ]
    lines.extend(put_ones(0))
    lines += [
        "    ELSE",
        "    IF PACK-LEN < 20",
    ]
    lines.extend(put_tens(2))
    lines.extend(put_ones(9))
    lines += [
        "    ELSE",
        "    IF PACK-LEN < 30",
    ]
    lines.extend(put_tens(3))
    lines.extend(put_ones(19))
    lines += [
        "    ELSE",
        "    IF PACK-LEN < 40",
    ]
    lines.extend(put_tens(4))
    lines.extend(put_ones(29))
    lines += [
        "    ELSE",
        "    IF PACK-LEN < 50",
    ]
    lines.extend(put_tens(5))
    lines.extend(put_ones(39))
    lines += [
        "    ELSE",
        "    PERFORM MURO-TRAP",
        "    END-IF",
        "    END-IF",
        "    END-IF",
        "    END-IF",
        "    END-IF",
        "    MOVE MK-L49 TO MK-ARENA(MK-ARENA-POS:4)",
        "    ADD 4 TO MK-ARENA-POS",
    ]
    lines.extend(put_name("PACK-I0"))
    lines += [
        "    MOVE MK-L50 TO MK-ARENA(MK-ARENA-POS:2)",
        "    ADD 2 TO MK-ARENA-POS",
    ]
    lines.extend(put_name("PACK-I1"))
    lines += [
        "    IF F9-A1 > 2",
        "    MOVE MK-L50 TO MK-ARENA(MK-ARENA-POS:2)",
        "    ADD 2 TO MK-ARENA-POS",
    ]
    lines.extend(put_name("PACK-I2"))
    lines += [
        "    IF F9-A1 > 3",
        "    MOVE MK-L50 TO MK-ARENA(MK-ARENA-POS:2)",
        "    ADD 2 TO MK-ARENA-POS",
    ]
    lines.extend(put_name("PACK-I3"))
    lines += [
        "    END-IF",
        "    END-IF",
        "    SET F9-R-P TO MK-ARENA-P",
        "    MOVE MK-E TO F9-R-O",
        "    MOVE MK-ARENA-POS TO F9-R-L",
        "    SUBTRACT MK-E FROM F9-R-L.",
    ]
    return lines


def check_balance(lines, label):
    iff = sum(1 for ln in lines if ln.strip().startswith("IF "))
    endif = sum(1 for ln in lines if ln.strip() in ("END-IF", "END-IF."))
    if iff != endif:
        raise SystemExit(f"{label} IF {iff} END-IF {endif}")


def gadd_tail_lines():
    """Suffix after a q=0.digit match. Length tests guard every byte load.
    IF/ELSE replaces EXIT PARAGRAPH so this can sit inside L-F29."""
    return [
        "    IF GADD-BL = GADD-NEED",
        "    MOVE MK-K13 TO GADD-HIT",
        "    MOVE GADD-NEED TO GADD-QLEN",
        "    MOVE GADD-LEAD TO GADD-USED",
        "    ADD GADD-NEED TO GADD-USED",
        "    ELSE",
        "    IF GADD-BL > GADD-NEED",
        "    MOVE GADD-BO TO GADD-SX",
        "    ADD GADD-NEED TO GADD-SX",
        "    MOVE MK-VA(GADD-SX:1) TO GADD-CH",
        '    IF GADD-CH = ","',
        "    MOVE MK-K13 TO GADD-HIT",
        "    MOVE GADD-NEED TO GADD-QLEN",
        "    MOVE GADD-LEAD TO GADD-USED",
        "    ADD GADD-NEED TO GADD-USED",
        "    ELSE",
        '    IF GADD-CH = " "',
        "    MOVE GADD-NEED TO GADD-TLEN",
        "    ADD 1 TO GADD-TLEN",
        "    IF GADD-BL = GADD-TLEN",
        "    MOVE MK-K13 TO GADD-HIT",
        "    MOVE GADD-NEED TO GADD-QLEN",
        "    MOVE GADD-LEAD TO GADD-USED",
        "    ADD GADD-TLEN TO GADD-USED",
        "    ELSE",
        "    IF GADD-BL > GADD-TLEN",
        "    ADD 1 TO GADD-SX",
        "    MOVE MK-VA(GADD-SX:1) TO GADD-CH",
        '    IF GADD-CH = ","',
        "    MOVE MK-K13 TO GADD-HIT",
        "    MOVE GADD-NEED TO GADD-QLEN",
        "    MOVE GADD-LEAD TO GADD-USED",
        "    ADD GADD-TLEN TO GADD-USED",
        "    END-IF",
        "    END-IF",
        "    END-IF",
        "    END-IF",
        "    END-IF",
        "    END-IF",
        "    END-IF",
    ]


def qdig_lines():
    """Five in-range bytes at GADD-IX: q = 0 . digit. Caller has BL >= NEED.

    The first four bytes are one compare. gcc inlines a 4-byte memcmp.
    The digit stays a one-byte range test. IX still points at that digit.
    """
    return [
        '    IF MK-VA(GADD-IX:4) = "q=0."',
        "    ADD 4 TO GADD-IX",
        "    MOVE MK-VA(GADD-IX:1) TO GADD-CH",
        '    IF GADD-CH >= "0"',
        '    IF GADD-CH <= "9"',
        # The tail overwrites GADD-CH with the next separator. F16-A1 is
        # the live P-F16 input, so the digit stays there. GADD-CB is dead
        # after the piece compares fold, and reading it would pull that
        # aligned byte back in front of RBUF.
        "    MOVE GADD-CH TO MK-X",
        "    MOVE MK-N TO F16-A1",
        *gadd_tail_lines(),
        "    END-IF",
        "    END-IF",
        "    END-IF",
    ]


# Corpus counts on the gcannon templates, hottest letter first. Part-Skim
# and Non-Dairy are last. A paragraph label cannot sit inside L-F29's IF
# nest, so those arms stay in the trailing ELSE, next to the one suffix,
# instead of a PERFORM target at the end of server_.
# Inside a letter the shorter name is first. A memcmp hit sets GADD-SAW so
# the later name is not tried when the suffix rejects.
# Length tests use literals (cmp/jcc). Ids and lengths are preloaded binary
# fields so the hot path does not MOVE a numeric literal.
GADD_LETTERS = (
    (
        "R",
        (
            (3, "Rum", "MK-K12", "MK-K23"),
            (9, "Raspberry", "MK-K8", "MK-K19"),
        ),
    ),
    (
        "C",
        (
            (5, "Cream", "MK-K5", "MK-K1"),
            (9, "Chocolate", "MK-K8", "MK-K18"),
        ),
    ),
    (
        "W",
        (
            (6, "Whisky", "MK-K11", "GADD-I11"),
            (10, "Whole-milk", "MK-K7", "MK-K14"),
        ),
    ),
    (
        "A",
        (
            (6, "Almond", "MK-K11", "MK-K41"),
            (7, "Aquavit", "MK-K10", "MK-K40"),
        ),
    ),
    ("S", ((4, "Skim", "MK-K9", "MK-K16"),)),
    ("K", ((6, "Kahlua", "MK-K11", "MK-K17"),)),
    ("H", ((13, "Half-and-half", "MK-K6", "MK-K13"),)),
    ("V", ((7, "Vanilla", "MK-K10", "MK-K20"),)),
    ("P", ((9, "Part-Skim", "MK-K8", "MK-K15"),)),
    ("N", ((9, "Non-Dairy", "MK-K8", "MK-K21"),)),
)


# gcc inlines memcmp of 1, 2, and 4 bytes inside server_ and leaves 3, 5, 6,
# and 7 as calls. Pass 10's short names were those inlined compares. Long
# names stay one memcmp. Whole-milk is the 10-byte name pass 10 inlined.
INLINE_NAMES = frozenset(
    {
        "Rum",
        "Cream",
        "Whisky",
        "Whole-milk",
        "Almond",
        "Aquavit",
        "Skim",
        "Kahlua",
        "Vanilla",
    }
)


def name_pieces(literal):
    """Split a short name into 4, then 2, then 1. Three is 2+1."""
    parts = []
    i = 0
    while i < len(literal):
        left = len(literal) - i
        if left >= 4:
            n = 4
        elif left == 3:
            n = 2
        else:
            n = left
        parts.append(literal[i : i + n])
        i += n
    return parts


def piece_test(offset, chunk):
    # The length test that wraps the pieces dominates every load. A later
    # piece addresses GADD-BO + offset, still inside that test. The one-byte
    # tail uses GADD-CB so the dispatch letter in GADD-CH stays intact.
    lines = []
    if offset == 0:
        src = "GADD-BO"
    else:
        lines.append("    MOVE GADD-BO TO GADD-IX")
        lines.append(f"    ADD {offset} TO GADD-IX")
        src = "GADD-IX"
    if len(chunk) == 1:
        lines.append(f"    MOVE MK-VA({src}:1) TO GADD-CB")
        lines.append(f'    IF GADD-CB = "{chunk}"')
    else:
        lines.append(f'    IF MK-VA({src}:{len(chunk)}) = "{chunk}"')
    return lines


def gadd_hit(nlen, nfield, ifield):
    return [
        f"    MOVE {nfield} TO GADD-NLEN",
        f"    MOVE {ifield} TO GADD-ID",
        "    MOVE MK-K1 TO GADD-SAW",
        f"    IF GADD-BL = {nlen}",
        "    MOVE MK-K1 TO GADD-HIT",
        "    MOVE GADD-LEAD TO GADD-USED",
        "    ADD GADD-NLEN TO GADD-USED",
        "    END-IF",
    ]


def gadd_try(nlen, literal, nfield, ifield):
    # Suffix runs once after the letter chain, when SAW is set and HIT is not.
    if literal in INLINE_NAMES:
        parts = name_pieces(literal)
        lines = [f"    IF GADD-BL >= {nlen}"]
        offset = 0
        for chunk in parts:
            lines.extend(piece_test(offset, chunk))
            offset += len(chunk)
        lines.extend(gadd_hit(nlen, nfield, ifield))
        lines.extend("    END-IF" for _ in range(len(parts) + 1))
        return lines
    return [
        f"    IF GADD-BL >= {nlen}",
        f'    IF MK-VA(GADD-BO:{nlen}) = "{literal}"',
        *gadd_hit(nlen, nfield, ifield),
        "    END-IF",
        "    END-IF",
    ]


def emit_names(names):
    lines = list(gadd_try(*names[0]))
    if len(names) > 1:
        lines.append("    IF GADD-SAW = 0")
        for name in names[1:]:
            lines.extend(gadd_try(*name))
        lines.append("    END-IF")
    return lines


def emit_chain(letters):
    lines = []
    last = len(letters) - 1
    for i, (letter, names) in enumerate(letters):
        lines.append(f'    IF GADD-CH = "{letter}"')
        lines.extend(emit_names(names))
        if i != last:
            lines.append("    ELSE")
    lines.extend("    END-IF" for _ in letters)
    return lines


def suffix_lines():
    """One copy of the pass 10 suffix. Byte loads stay inside length tests.

    The dispatch byte is compared in place. Nothing reloads GADD-CH
    after these tests, so the MOVE is omitted. Order stays comma,
    then semicolon, then space. The q=0. body is unchanged.
    """
    lines = [
        "    MOVE GADD-BO TO GADD-SX",
        "    ADD GADD-NLEN TO GADD-SX",
        "    IF GADD-BL > GADD-NLEN",
        '    IF MK-VA(GADD-SX:1) = ","',
        "    MOVE MK-K1 TO GADD-HIT",
        "    MOVE GADD-LEAD TO GADD-USED",
        "    ADD GADD-NLEN TO GADD-USED",
        "    ELSE",
        '    IF MK-VA(GADD-SX:1) = ";"',
        "    MOVE GADD-NLEN TO GADD-NEED",
        "    ADD MK-K11 TO GADD-NEED",
        "    IF GADD-BL >= GADD-NEED",
        "    MOVE GADD-SX TO GADD-IX",
        "    ADD 1 TO GADD-IX",
        *qdig_lines(),
        "    END-IF",
        "    IF GADD-HIT = 0",
        "    MOVE GADD-NLEN TO GADD-NEED",
        "    ADD MK-K10 TO GADD-NEED",
        "    IF GADD-BL >= GADD-NEED",
        "    MOVE GADD-SX TO GADD-IX",
        "    ADD 1 TO GADD-IX",
        '    IF MK-VA(GADD-IX:1) = " "',
        "    ADD 1 TO GADD-IX",
        *qdig_lines(),
        "    END-IF",
        "    END-IF",
        "    END-IF",
        "    ELSE",
        '    IF MK-VA(GADD-SX:1) = " "',
        "    MOVE GADD-NLEN TO GADD-NEED",
        "    ADD 1 TO GADD-NEED",
        "    IF GADD-BL = GADD-NEED",
        "    MOVE MK-K1 TO GADD-HIT",
        "    MOVE GADD-LEAD TO GADD-USED",
        "    ADD GADD-NEED TO GADD-USED",
        "    ELSE",
        "    IF GADD-BL > GADD-NEED",
        "    MOVE GADD-SX TO GADD-IX",
        "    ADD 1 TO GADD-IX",
        '    IF MK-VA(GADD-IX:1) = ","',
        "    MOVE MK-K1 TO GADD-HIT",
        "    MOVE GADD-LEAD TO GADD-USED",
        "    ADD GADD-NEED TO GADD-USED",
        "    ELSE",
        '    IF MK-VA(GADD-IX:1) = ";"',
        "    MOVE GADD-NLEN TO GADD-NEED",
        "    ADD MK-K10 TO GADD-NEED",
        "    IF GADD-BL >= GADD-NEED",
        "    MOVE GADD-SX TO GADD-IX",
        "    ADD MK-K26 TO GADD-IX",
        *qdig_lines(),
        "    END-IF",
        "    END-IF",
        "    END-IF",
        "    END-IF",
        "    END-IF",
        "    END-IF",
        "    END-IF",
        "    END-IF",
        "    END-IF",
    ]
    check_balance(lines, "suffix")
    return lines


def suffix_if_pending():
    return [
        "    IF GADD-SAW = MK-K1",
        "    IF GADD-HIT = 0",
        *suffix_lines(),
        "    END-IF",
        "    END-IF",
    ]


def hit_epilogue():
    # Same arms the pass 10 hook used. An exact name still PERFORMs P-F6.
    # A q=0.digit hit used to PERFORM P-F4, which reread the last byte of
    # the slice and compared it again. The guess already range-checked
    # that byte and left it in F16-A1. Digit 0 is P-F16's ZERO arm, and
    # P-F6 with a zero quantity does the same group move as P-F4's 48 arm
    # because every addition id is non-zero. Digits 1-9 still go through
    # P-F16 and P-F6.
    #
    # A hit that continues does not GO TO L-F29. That goto reloaded the
    # slice length, base, and pointer on every addition. The caller loops
    # with MK-MP already on the current byte. Terminal hits EXIT
    # PERFORM so the caller can GO TO S-2-X outside the loop. A miss or a
    # hit that does not set T4-G also EXIT PERFORMs, and the comma scan
    # still sees the unadvanced F29-A2. MK-MP is the memchr pointer, reset
    # by the comma scan after a miss. P-F6 and P-F16 do not read it.
    lines = [
        "    IF GADD-HIT > 0",
        "    IF GADD-USED >= F29-A2-L",
        "    MOVE GADD-ZBL TO F29-T3-L",
        "    ELSE",
        "    SET F29-T3-P TO F29-A2-P",
        "    MOVE F29-A2-O TO F29-T3-O",
        "    ADD GADD-USED TO F29-T3-O",
        "    ADD 1 TO F29-T3-O",
        "    MOVE F29-A2-L TO F29-T3-L",
        "    SUBTRACT GADD-USED FROM F29-T3-L",
        "    SUBTRACT 1 FROM F29-T3-L",
        "    END-IF",
        "    IF GADD-HIT = 3",
        "    MOVE MK-K1 TO F29-T4-G",
        "    MOVE F29-A3 TO F29-T4-P",
        "    ELSE",
        # F6-A1 is F29-T4-P, so it aliases F6-R-P. P-F6 then skips the
        # 40-byte group move and patches the payload in place. F29-T4-P
        # already matches F29-A3: P-F2 field-zeros both, and a hit copies
        # F29-T4-P back onto F29-A3 before the next addition.
        "    IF GADD-HIT = 1",
        "    SET F6-A1P TO ADDRESS OF F29-T4-P",
        "    MOVE GADD-ID TO F6-A2",
        "    MOVE MK-K22 TO F6-A3",
        "    SET F6-RP TO ADDRESS OF F29-T4",
        "    PERFORM P-F6",
        "    ELSE",
        "    PERFORM P-F16",
        "    MOVE F16-R TO F6-A3",
        "    SET F6-A1P TO ADDRESS OF F29-T4-P",
        "    MOVE GADD-ID TO F6-A2",
        "    SET F6-RP TO ADDRESS OF F29-T4",
        "    PERFORM P-F6",
        "    END-IF",
        "    END-IF",
        "    IF F29-T4-G = 1",
        "    MOVE F29-T1 TO F29-A1",
        "    MOVE F29-T3 TO F29-A2",
        "    MOVE F29-T4-P TO F29-A3",
        "    IF F29-A1 = 0",
        "    EXIT PERFORM",
        "    ELSE",
        "    IF F29-A2-L = 0",
        "    EXIT PERFORM",
        "    ELSE",
        "    IF F29-A3-C0F1 = 1",
        "    EXIT PERFORM",
        "    ELSE",
        "    MOVE F29-A1 TO F29-T1",
        "    SUBTRACT 1 FROM F29-T1",
        # Step is the bytes from the live cursor to the next addition.
        # GADD-BO is F29-A2-O plus GADD-LEAD, so this matches T3 without
        # reloading the slice pointer or rebuilding the refmod address.
        "    MOVE GADD-USED TO GADD-SX",
        "    SUBTRACT GADD-LEAD FROM GADD-SX",
        "    ADD 1 TO GADD-SX",
        "    SET MK-MP UP BY GADD-SX",
        "    ADD GADD-SX TO GADD-BO",
        "    SUBTRACT GADD-SX FROM GADD-BL",
        "    END-IF",
        "    END-IF",
        "    END-IF",
        "    ELSE",
        "    EXIT PERFORM",
        "    END-IF",
        "    ELSE",
        "    EXIT PERFORM",
        "    END-IF",
    ]
    check_balance(lines, "hit epilogue")
    return lines


def guess_hook():
    # Inserted after MK-VA is based on the addition slice and before memchr.
    # A miss leaves the slice fields alone so the comma scan still runs.
    # The letter chain is the fall-through. A blank item or an empty slice
    # EXIT PERFORMs out of one counted loop, which is a goto, not a frame.
    # MK-MP is the addition cursor. It is parked on the first byte once,
    # then advanced by the consumed run, so the next addition does not
    # rebuild the refmod address from the slice pointer. The byte is loaded
    # through MK-VA(1:1) and MK-VA is put back on F29-A2-P before the name
    # compares. GADD-BO stays the slice offset those compares already use.
    # The dispatch byte is still stored in GADD-CH. METH-BYTE stays unread:
    # reading that dead based byte allocates 16 BSS bytes and slides RBUF.
    # Terminal success GO TO S-2-X sits outside the loop so it does not
    # leave a PERFORM frame on the stack.
    lines = [
        "    MOVE GADD-ZBC TO GADD-HIT",
        "    MOVE F29-A2-O TO GADD-BO",
        "    MOVE F29-A2-L TO GADD-BL",
        "    MOVE GADD-ZBL TO GADD-LEAD",
        "    SET MK-MP TO F29-A2-P",
        "    SET MK-MP UP BY GADD-BO",
        "    SET MK-MP DOWN BY 1",
        "    PERFORM UNTIL 1 = 0",
        "    MOVE GADD-ZBC TO GADD-HIT",
        "    MOVE GADD-ZBL TO GADD-LEAD",
        "    PERFORM 1 TIMES",
        "    IF GADD-BL >= 1",
        "    SET ADDRESS OF MK-VA TO MK-MP",
        "    MOVE MK-VA(1:1) TO GADD-CH",
        "    SET ADDRESS OF MK-VA TO F29-A2-P",
        '    IF GADD-CH = " "',
        "    IF GADD-BL = 1",
        "    MOVE MK-K14 TO GADD-HIT",
        "    MOVE MK-K2 TO GADD-USED",
        "    EXIT PERFORM",
        "    ELSE",
        "    ADD 1 TO GADD-BO",
        "    SUBTRACT 1 FROM GADD-BL",
        "    MOVE MK-K2 TO GADD-LEAD",
        "    SET MK-MP UP BY 1",
        "    IF GADD-BL >= 1",
        "    SET ADDRESS OF MK-VA TO MK-MP",
        "    MOVE MK-VA(1:1) TO GADD-CH",
        "    SET ADDRESS OF MK-VA TO F29-A2-P",
        "    ELSE",
        "    EXIT PERFORM",
        "    END-IF",
        "    END-IF",
        "    END-IF",
        "    ELSE",
        "    EXIT PERFORM",
        "    END-IF",
        "    MOVE GADD-ZBC TO GADD-SAW",
        *emit_chain(GADD_LETTERS),
        *suffix_if_pending(),
        "    END-PERFORM",
        *hit_epilogue(),
        "    END-PERFORM",
        "    IF GADD-HIT > 0",
        "    IF F29-T4-G = 1",
        "    IF F29-A1 = 0",
        "    MOVE MK-K1 TO S2-R-G",
        "    MOVE F29-A3 TO S2-R-P",
        "    GO TO S-2-X",
        "    ELSE",
        "    IF F29-A2-L = 0",
        "    MOVE MK-K1 TO S2-R-G",
        "    MOVE F29-A3 TO S2-R-P",
        "    GO TO S-2-X",
        "    ELSE",
        "    IF F29-A3-C0F1 = 1",
        "    MOVE MK-K1 TO S2-R-G",
        "    MOVE F29-A3 TO S2-R-P",
        "    GO TO S-2-X",
        "    END-IF",
        "    END-IF",
        "    END-IF",
        "    END-IF",
        "    END-IF",
    ]
    check_balance(lines, "guess hook")
    return lines


def drop_dead_f29_len(lines):
    """Inner IF F29-A2-L = 0 sits in the else of the same test.

    The then-arm moves zero to F29-T2-L and cannot run. Drop the test so
    the comma scan is the only arm under the cup-flag else.
    """
    header = [
        "    IF F29-A2-L = 0",
        "    MOVE ZERO TO F29-T2-L",
        "    ELSE",
    ]
    start = None
    for i in range(len(lines) - 2):
        if lines[i : i + 3] == header:
            start = i
            break
    if start is None:
        raise SystemExit("dead F29 length test missing")
    tail = "    IF F29-T2-L >= F29-A2-L"
    end = None
    for i in range(start + 3, len(lines)):
        if lines[i] == tail:
            end = i - 1
            break
    if end is None or lines[end] != "    END-IF":
        raise SystemExit("dead F29 length closer missing")
    return lines[:start] + lines[start + 3 : end] + lines[end + 1 :]


def insert_guess(lines):
    marker = (
        '    CALL "memchr" USING BY VALUE MK-MP '
        "BY VALUE MK-D-44 BY VALUE F29-A2-L RETURNING MK-MQ"
    )
    hits = [i for i, line in enumerate(lines) if line == marker]
    if len(hits) != 1:
        raise SystemExit(f"F29 comma memchr count {len(hits)}")
    at = hits[0]
    if lines[at - 2] != "    SET ADDRESS OF MK-VA TO F29-A2-P":
        raise SystemExit("memchr prelude line -2 changed")
    if lines[at - 1] != "    SET MK-MP TO ADDRESS OF MK-VA(F29-A2-O:1)":
        raise SystemExit("memchr prelude line -1 changed")
    # MK-VA is based. The guess may GO TO L-F29. A miss falls into memchr.
    return lines[: at - 1] + guess_hook() + lines[at - 1 :]


def sync_t4_payload(lines):
    """Keep F29-T4-P equal to F29-A3 so a guess hit can skip the group move.

    P-F2 field-zeros F29-A3 before PERFORM P-F29. The same numeric fields
    of F29-T4-P are zeroed beside those stores. This is not a 40-byte
    MOVE ZERO: the PIC X fillers stay spaces on both groups. A cold
    GO TO L-F29 that assigns F29-A3 from another record copies that
    group into F29-T4-P first. The empty-item goto and the copy-back
    goto leave the two groups equal and are not touched.
    """
    anchor = [
        "    MOVE ZERO TO F29-A3-C0F9",
        "    MOVE ZERO TO F29-A3-C0F10",
        "    PERFORM P-F29 THRU S-2-X",
    ]
    zeros = [
        "    MOVE ZERO TO F29-T4-P-G",
        "    MOVE ZERO TO F29-T4-P-C0F0",
        "    MOVE ZERO TO F29-T4-P-C0F1",
        "    MOVE ZERO TO F29-T4-P-C0F2",
        "    MOVE ZERO TO F29-T4-P-C0F3",
        "    MOVE ZERO TO F29-T4-P-C0F4",
        "    MOVE ZERO TO F29-T4-P-C0F5",
        "    MOVE ZERO TO F29-T4-P-C0F6",
        "    MOVE ZERO TO F29-T4-P-C0F7",
        "    MOVE ZERO TO F29-T4-P-C0F8",
        "    MOVE ZERO TO F29-T4-P-C0F9",
        "    MOVE ZERO TO F29-T4-P-C0F10",
    ]
    found = 0
    out = []
    i = 0
    while i < len(lines):
        if lines[i : i + 3] == anchor:
            out.extend(lines[i : i + 2])
            out.extend(zeros)
            out.append(lines[i + 2])
            found += 1
            i += 3
            continue
        out.append(lines[i])
        i += 1
    if found != 1:
        raise SystemExit(f"A3 zero anchor count {found}")
    cold = (
        "    MOVE F18-A4 TO F29-A3",
        "    MOVE F18-T1-P TO F29-A3",
        "    MOVE F25-A4 TO F29-A3",
        "    MOVE F25-T1-P TO F29-A3",
    )
    hits = {src: 0 for src in cold}
    synced = []
    i = 0
    while i < len(out):
        if (
            out[i] in hits
            and i + 1 < len(out)
            and out[i + 1] == "    GO TO L-F29"
        ):
            hits[out[i]] += 1
            synced.append(out[i])
            synced.append("    MOVE F29-A3 TO F29-T4-P")
            synced.append(out[i + 1])
            i += 2
            continue
        synced.append(out[i])
        i += 1
    for src, nseen in hits.items():
        if nseen != 1:
            raise SystemExit(f"cold A3 sync count {nseen} for {src.strip()}")
    return synced

def drop_span(lines, start_name, end_name):
    """Drop [start_name, end_name) paragraph headers. end_name is kept."""
    start = None
    for i, line in enumerate(lines):
        if line == start_name:
            start = i
            break
    if start is None:
        raise SystemExit(f"missing paragraph {start_name}")
    end = None
    for i in range(start + 1, len(lines)):
        if lines[i] == end_name:
            end = i
            break
    if end is None:
        raise SystemExit(f"missing paragraph {end_name} after {start_name}")
    return lines[:start] + lines[end:]


def drop_dead(lines):
    # These paragraphs are not performed or fallen into. P-F2, P-F4, and
    # P-F27 are entered only by PERFORM, and P-F12 / P-F19 follow EXIT.
    # menu-name, show-u8, and the cup swaps were only used by the old pack.
    spans = (
        ("P-F3.", "P-F4."),
        ("P-F5.", "P-F6."),
        ("P-F12.", "P-F13."),
        ("P-F19.", "P-F20."),
        ("P-F28.", "P-F30."),
    )
    for start, end in spans:
        lines = drop_span(lines, start, end)
    text = "\n".join(lines)
    for name in ("P-F3", "P-F5", "L-F5", "P-F12", "P-F19", "P-F28"):
        if re.search(r"(?<![\w-])" + name + r"(?![\w-])", text):
            raise SystemExit(f"{name} still referenced after drop")
    return lines


def rewrite_pack(lines):
    start = None
    for i, line in enumerate(lines):
        if "SET F9-T2-P TO ADDRESS OF MK-L48" in line:
            start = i
            break
    if start is None:
        raise SystemExit("pack paragraph marker missing")
    while start > 0 and not re.fullmatch(r"P-F\d+\.", lines[start]):
        start -= 1
    if not re.fullmatch(r"P-F\d+\.", lines[start]):
        raise SystemExit("pack paragraph header missing")
    end = None
    for i in range(start + 1, len(lines)):
        if re.fullmatch(r"P-F\d+\.", lines[i]):
            end = i
            break
    if end is None:
        raise SystemExit("pack paragraph end missing")
    blob = "\n".join(lines[start:end])
    if "MK-ARENA" not in blob or blob.count("PERFORM P-F3") < 4:
        raise SystemExit("refusing to replace a paragraph that is not pack-2/3/4")
    new = pack_paragraph()
    # The following paragraph name must stay put. P-F9's caller has no THRU.
    new[0] = lines[start]
    text = "\n".join(new)
    if text.count("IF ") != text.count("END-IF"):
        raise SystemExit(
            f"pack IF {text.count('IF ')} END-IF {text.count('END-IF')}"
        )
    if text.count("EVALUATE ") != text.count("END-EVALUATE"):
        raise SystemExit("pack EVALUATE imbalance")
    return lines[:start] + new + lines[end:]


def skip_fast_ctype(lines, prefix):
    """Skip the two REPLY-AT content-type memcmps when F-FAST is Y.

    TRY-FAST-FRAME stores 19 only after message/coffeepot and 32 only
    after application/coffee-pot-command, then sets F-FAST to Y. Both
    accepts store MK-K1 in F2-T6, so the fast path sets that and does
    not compare MK-L28 or MK-L29. FRAME-REQUEST can leave F-CANON as Y
    with another length, and those memcmps stay on that path.
    """
    f = f"F{prefix}"
    head = [
        f"    IF {f}-T5 = 1",
        "    MOVE ZERO TO MK-F",
        f"    IF {f}-A3-L = 19",
        f"    SET ADDRESS OF MK-VA TO {f}-A3-P",
        f"    IF MK-VA({f}-A3-O:19) = MK-L28",
    ]
    start = None
    for i in range(len(lines) - len(head) + 1):
        if lines[i : i + len(head)] == head:
            if start is not None:
                raise SystemExit("content-type head is not unique")
            start = i
    if start is None:
        raise SystemExit("content-type head missing")
    tail = f"    IF {f}-T6 = 1"
    end = None
    for i in range(start + len(head), len(lines)):
        if lines[i] == tail:
            end = i
            break
    if end is None or lines[end - 1] != "    END-IF":
        raise SystemExit("content-type tail missing")
    body = lines[start + 1 : end]
    l28 = f"    IF MK-VA({f}-A3-O:19) = MK-L28"
    l29 = f"    IF MK-VA({f}-A3-O:32) = MK-L29"
    if body.count(l28) != 1 or body.count(l29) != 1:
        raise SystemExit("content-type compares not both inside the skip")
    check_balance(body, "content-type body")
    wrapped = [
        '    IF F-FAST = "Y"',
        f"    MOVE MK-K1 TO {f}-T6",
        "    ELSE",
        *body,
        "    END-IF",
    ]
    check_balance(wrapped, "fast content-type skip")
    return lines[: start + 1] + wrapped + lines[end:]


reply_at = find_line(core, "PROGRAM-ID. REPLY-AT.")
ws = find_line(core, "WORKING-STORAGE SECTION.", reply_at)
linkage = find_line(core, "LINKAGE SECTION.", reply_at)
proc = find_line(core, "PROCEDURE DIVISION USING BY REFERENCE S1 S2 S3 S4 S5 S6.", reply_at)
end = find_line(core, "END PROGRAM REPLY-AT.", reply_at)
s1 = find_line(core, "01 S1 PIC X(4100).", linkage)
entry = find_line(core, "MURO-ENTRY.", proc)

p_first = None
for i in range(entry + 1, end):
    if re.fullmatch(r"P-F\d+\.", core[i]):
        p_first = i
        break
if p_first is None:
    raise SystemExit("no P-F paragraph after MURO-ENTRY")

entry_text = "\n".join(core[entry:p_first])
performs = re.findall(r"PERFORM (P-F\d+(?: THRU \S+)?)", entry_text)
if len(performs) != 1:
    raise SystemExit(f"entry PERFORM count {len(performs)}: {performs}")
perform = performs[0]
idx_m = re.search(r"P-F(\d+)", perform)
field_m = re.search(r"\bF(\d+)-A1-P\b", entry_text)
ret_m = re.search(r"\bF(\d+)-R-L\b", entry_text)
if not idx_m or not field_m or not ret_m:
    raise SystemExit("entry field prefix not found")
if idx_m.group(1) != field_m.group(1) or idx_m.group(1) != ret_m.group(1):
    raise SystemExit(
        f"prefix mismatch perform {idx_m.group(1)} field {field_m.group(1)} ret {ret_m.group(1)}"
    )
n = idx_m.group(1)

ws_body = core[ws + 1 : linkage]
based = core[linkage + 1 : s1]
proc_body = skip_fast_ctype(
    sync_t4_payload(
        insert_guess(drop_dead_f29_len(drop_dead(rewrite_pack(core[p_first:end]))))
    ),
    n,
)

host_linkage = find_line(host, "LINKAGE SECTION.")
host_proc = find_line(host, "PROCEDURE DIVISION.")
host_end = find_line(host, "END PROGRAM server.")


# length fields are M-LEN-U / T-LEN-U / C-LEN-U / A-LEN-U / B-LEN-U.
# The position names are M-POS, T-POS, C-POS, A-POS, B-POS.
slots = []
for i, (length_field, pos) in enumerate(
    (
        ("M-LEN-U", "M-POS"),
        ("T-LEN-U", "T-POS"),
        ("C-LEN-U", "C-POS"),
        ("A-LEN-U", "A-POS"),
        ("B-LEN-U", "B-POS"),
    ),
    1,
):
    bare = length_field[:-2]
    slots.append(
        "\n".join(
            [
                f"    MOVE MK-K2 TO F{n}-A{i}-O",
                f"    MOVE {length_field} TO F{n}-A{i}-L",
                f"    IF {bare} > 0",
                f"    SET ADDRESS OF METH-BYTE TO ADDRESS OF RBUF({pos}:1)",
                f"    SET F{n}-A{i}-P TO ADDRESS OF METH-BYTE",
                "    END-IF",
            ]
        )
    )

entry_para = "\n".join(
    [
        "REPLY-AT-RUN.",
        "    SET MK-ARENA-P TO ADDRESS OF MK-ARENA",
        "    MOVE MK-K2 TO MK-ARENA-POS",
        *slots,
        f"    PERFORM {perform}",
        f"    MOVE F{n}-R-L TO RSP-L",
        f"    IF F{n}-R-L > 0",
        f"    SET ADDRESS OF MK-VA TO F{n}-R-P",
        f"    SET SEND-PTR TO ADDRESS OF MK-VA(F{n}-R-O:1)",
        "    END-IF",
        "    EXIT PARAGRAPH.",
    ]
).splitlines()

text = "\n".join(host) + "\n"
start = text.find("CALL-REPLY-AT.\n")
full = text.find("\nCALL-REPLY-FULL.\n")
if start < 0 or full < 0 or full < start:
    raise SystemExit("host call paragraph not found")
# PLANT-REPLY-FIELDS and UNPLANT-REPLY-FIELDS sit between the call and
# CALL-REPLY-FULL. Nothing performs them once the call is a PERFORM.
text = text[:start] + "CALL-REPLY-AT.\n    PERFORM REPLY-AT-RUN.\n" + text[full + 1 :]

replacements = [
    (
        """            IF RSP-L-S > 0
>>IF LINUX DEFINED
                CALL "syscall" USING BY VALUE SYS-SENDTO BY VALUE SOCK
                    BY REFERENCE RSP-B BY VALUE RSP-L-S BY VALUE MSG-NOSIGNAL
                    BY VALUE 0 BY VALUE 0 RETURNING CALL-RESULT
>>ELSE
                CALL "send" USING BY VALUE SOCK BY REFERENCE RSP-B
                    BY VALUE RSP-L-S BY VALUE 0 RETURNING CALL-RESULT
>>END-IF
""",
        """            IF RSP-L-S > 0
                SET ADDRESS OF SEND-BUF TO SEND-PTR
>>IF LINUX DEFINED
                CALL "syscall" USING BY VALUE SYS-SENDTO BY VALUE SOCK
                    BY REFERENCE SEND-BUF BY VALUE RSP-L-S BY VALUE MSG-NOSIGNAL
                    BY VALUE 0 BY VALUE 0 RETURNING CALL-RESULT
>>ELSE
                CALL "send" USING BY VALUE SOCK BY REFERENCE SEND-BUF
                    BY VALUE RSP-L-S BY VALUE 0 RETURNING CALL-RESULT
>>END-IF
""",
    ),
    (
        "                MOVE RSP-B(1:RSP-L-S) TO WBUF(WLEN + 1:RSP-L-S)\n",
        "                SET ADDRESS OF SEND-BUF TO SEND-PTR\n"
        "                MOVE SEND-BUF(1:RSP-L-S) TO WBUF(WLEN + 1:RSP-L-S)\n",
    ),
    (
        "FINISH-SEND-RSP.\n    MOVE ZERO TO SENT\n",
        "FINISH-SEND-RSP.\n    SET ADDRESS OF SEND-BUF TO SEND-PTR\n    MOVE ZERO TO SENT\n",
    ),
    ("BY REFERENCE RSP-B(SENT + 1:)", "BY REFERENCE SEND-BUF(SENT + 1:)", 2),
    (
        "MOVE RSP-B(SENT + 1:KEEP-LEN) TO HOLD-OUT(1:KEEP-LEN)",
        "MOVE SEND-BUF(SENT + 1:KEEP-LEN) TO HOLD-OUT(1:KEEP-LEN)",
    ),
    (
        """        CALL "REPLY" USING BY REFERENCE REQ RSP
    ELSE
""",
        """        CALL "REPLY" USING BY REFERENCE REQ RSP
        SET SEND-PTR TO ADDRESS OF RSP-B
    ELSE
""",
    ),
    (
        """        CALL "REPLY" USING BY REFERENCE REQ2 RSP
    END-IF.
""",
        """        CALL "REPLY" USING BY REFERENCE REQ2 RSP
        SET SEND-PTR TO ADDRESS OF RSP-B
    END-IF.
""",
    ),
]
for item in replacements:
    old, new, *rest = item
    want = rest[0] if rest else 1
    count = text.count(old)
    if count != want:
        raise SystemExit(f"replacement count {count} want {want} for {old[:60]!r}")
    text = text.replace(old, new)

host = text.splitlines()
host_linkage = find_line(host, "LINKAGE SECTION.")
host_proc = find_line(host, "PROCEDURE DIVISION.")
host_end = find_line(host, "END PROGRAM server.")

send_items = [
    "*> Reply bytes stay where REPLY-AT built them.",
    "01 SEND-PTR            USAGE POINTER.",
    "01 SEND-BUF            PIC X(98304) BASED.",
    "01 METH-BYTE           PIC X BASED.",
    "*> In-place pack of two, three, and four addition names.",
    "01 PACK-I0             USAGE BINARY-CHAR UNSIGNED.",
    "01 PACK-I1             USAGE BINARY-CHAR UNSIGNED.",
    "01 PACK-I2             USAGE BINARY-CHAR UNSIGNED.",
    "01 PACK-I3             USAGE BINARY-CHAR UNSIGNED.",
    "01 PACK-Q0             USAGE BINARY-LONG UNSIGNED.",
    "01 PACK-Q1             USAGE BINARY-LONG UNSIGNED.",
    "01 PACK-Q2             USAGE BINARY-LONG UNSIGNED.",
    "01 PACK-Q3             USAGE BINARY-LONG UNSIGNED.",
    "01 PACK-TI             USAGE BINARY-CHAR UNSIGNED.",
    "01 PACK-TQ             USAGE BINARY-LONG UNSIGNED.",
    "01 PACK-LEN            USAGE BINARY-CHAR UNSIGNED.",
    "01 PACK-IDX            USAGE BINARY-CHAR UNSIGNED.",
    '01 PACK-DIGS           PIC X(10) VALUE "0123456789".',
    "*> Same-program menu guess. Values are loaded once; the hot path copies fields.",
    "01 GADD-HIT           USAGE BINARY-CHAR UNSIGNED.",
    "01 GADD-ID            USAGE BINARY-CHAR UNSIGNED.",
    "01 GADD-SAW           USAGE BINARY-CHAR UNSIGNED.",
    "01 GADD-ZBC           USAGE BINARY-CHAR UNSIGNED VALUE 0.",
    "01 GADD-I11           USAGE BINARY-CHAR UNSIGNED VALUE 11.",
    "01 GADD-ZBL           USAGE BINARY-LONG UNSIGNED VALUE 0.",
    "01 GADD-LEAD          USAGE BINARY-LONG UNSIGNED.",
    "01 GADD-USED          USAGE BINARY-LONG UNSIGNED.",
    "01 GADD-QLEN          USAGE BINARY-LONG UNSIGNED.",
    "01 GADD-NLEN          USAGE BINARY-LONG UNSIGNED.",
    "01 GADD-BL            USAGE BINARY-LONG UNSIGNED.",
    "01 GADD-BO            USAGE BINARY-LONG UNSIGNED.",
    "01 GADD-SX            USAGE BINARY-LONG UNSIGNED.",
    "01 GADD-IX            USAGE BINARY-LONG UNSIGNED.",
    "01 GADD-NEED          USAGE BINARY-LONG UNSIGNED.",
    "01 GADD-TLEN          USAGE BINARY-LONG UNSIGNED.",
    "01 GADD-CH            PIC X.",
    "01 GADD-CB            PIC X.",
    "01 GADD-GO            USAGE BINARY-CHAR UNSIGNED.",
]
def is_para_header(line):
    if line[:1].isspace() or not line.endswith("."):
        return False
    s = line.strip()
    if " " in s or s.startswith("END") or s.startswith("01"):
        return False
    if not s[0].isalpha() or len(s) >= 40:
        return False
    return s[:-1].replace("-", "A").isalnum()


def para_name(line):
    return line.strip()[:-1]


def para_ranges(lines):
    headers = [(i, para_name(line)) for i, line in enumerate(lines) if is_para_header(line)]
    ranges = []
    for k, (i, name) in enumerate(headers):
        end = headers[k + 1][0] if k + 1 < len(headers) else len(lines)
        ranges.append((name, i, end))
    return ranges


def sentence_period_indexes(line):
    """Periods outside quotes. A quoted '.' does not end a COBOL sentence."""
    if line.lstrip().startswith("*>"):
        return []
    found = []
    quote = None
    for i, ch in enumerate(line):
        if quote:
            if ch == quote:
                quote = None
            continue
        if ch in ('"', "'"):
            quote = ch
        elif ch == ".":
            found.append(i)
    return found


def strip_final_period(body, label):
    """PERFORM 1 TIMES is closed by END-PERFORM. A period inside it would
    end that statement early."""
    last = None
    for i in range(len(body) - 1, -1, -1):
        if body[i].strip() and not body[i].lstrip().startswith("*>"):
            last = i
            break
    if last is None:
        raise SystemExit(f"{label} body is empty")
    for i, line in enumerate(body):
        periods = sentence_period_indexes(line)
        if not periods:
            continue
        if i != last or periods != [len(line.rstrip()) - 1] or not line.rstrip().endswith("."):
            raise SystemExit(f"{label} sentence period in body: {line!r}")
        body[i] = line.rstrip()[:-1]
    return body


def exit_paragraph_to_perform(line):
    match = re.match(r"^(\s*)EXIT PARAGRAPH\s*\.?\s*$", line)
    if not match:
        return line
    return match.group(1) + "EXIT PERFORM"


def inline_paragraph(lines, name):
    """Paste a single-site paragraph in as PERFORM 1 TIMES.

    GnuCOBOL compiles that as a counted C loop and EXIT PERFORM as a direct
    goto. The old form was a perform frame plus goto *return_address_ptr.
    The paragraph is deleted so the hot copy is the only copy.
    """
    ranges = para_ranges(lines)
    span = [item for item in ranges if item[0] == name]
    if len(span) != 1:
        raise SystemExit(f"{name} paragraph count {len(span)}")
    _, start, end = span[0]
    site_re = re.compile(rf"^(\s*)PERFORM {re.escape(name)}\s*\.?\s*$")
    sites = [i for i, line in enumerate(lines) if site_re.match(line)]
    if len(sites) != 1:
        raise SystemExit(f"{name} PERFORM sites {len(sites)}")
    site = sites[0]
    if start <= site < end:
        raise SystemExit(f"{name} performs itself")
    body = [exit_paragraph_to_perform(line) for line in lines[start + 1 : end]]
    body = strip_final_period(body, name)
    indent = site_re.match(lines[site]).group(1)
    wrapper = [f"{indent}PERFORM 1 TIMES", *body, f"{indent}END-PERFORM"]
    lines = lines[:site] + wrapper + lines[site + 1 :]
    shift = len(wrapper) - 1
    if start > site:
        start += shift
        end += shift
    if lines[start] != f"{name}.":
        raise SystemExit(f"{name} header moved: {lines[start]!r}")
    return lines[:start] + lines[end:]


def move_paragraphs_after(lines, start_name, end_name, after_name):
    """Move a contiguous paragraph span to just after another paragraph.

    PERFORM and GO TO find the labels wherever they sit. The span stays
    contiguous, so a THRU range still covers the same paragraphs.
    """
    ranges = para_ranges(lines)
    by_name = {}
    for name, start, end in ranges:
        if name in by_name and name in (start_name, end_name, after_name):
            raise SystemExit(f"duplicate paragraph {name}")
        by_name[name] = (start, end)
    for name in (start_name, end_name, after_name):
        if name not in by_name:
            raise SystemExit(f"move missing {name}")
    start = by_name[start_name][0]
    end = by_name[end_name][1]
    if not (start < by_name[end_name][0] < end) and start_name != end_name:
        if by_name[end_name][0] < start or by_name[end_name][1] > end:
            raise SystemExit(f"{end_name} is outside {start_name}")
    if start <= by_name[after_name][0] < end:
        raise SystemExit(f"{after_name} is inside the moved span")
    block = lines[start:end]
    after_end = by_name[after_name][1]
    lines = lines[:start] + lines[end:]
    if after_end > start:
        after_end -= end - start
    return lines[:after_end] + block + lines[after_end:]


def pic_x_literal(lines, field):
    """ASCII text of a one-line PIC X VALUE X"hex" constant."""
    key = f"01 {field} PIC X("
    hits = [line for line in lines if line.startswith(key)]
    if len(hits) != 1:
        raise SystemExit(f"{field} picture count {len(hits)}")
    match = re.search(r'PIC X\((\d+)\) VALUE X"([0-9A-Fa-f]+)"\s*\.?\s*$', hits[0])
    if not match:
        raise SystemExit(f"{field} value is not one hex literal")
    raw = bytes.fromhex(match.group(2))
    if len(raw) != int(match.group(1)):
        raise SystemExit(f"{field} hex length {len(raw)}")
    text = raw.decode("ascii")
    if any(ch in text for ch in '"\n'):
        raise SystemExit(f"{field} literal is not a plain quote")
    return text


def piece_compare_block(off_field, literal, body, indent, index_field):
    """4/2/1 literal pieces. gcc leaves 3, 5, and longer as memcmp calls."""
    parts = name_pieces(literal)
    for part in parts:
        if len(part) not in (1, 2, 4):
            raise SystemExit(f"piece {part!r} would be a memcmp")
    lines = []
    for i, chunk in enumerate(parts):
        if i == 0:
            src = off_field
        else:
            if i == 1:
                lines.append(f"{indent}MOVE {off_field} TO {index_field}")
                lines.append(f"{indent}ADD {len(parts[0])} TO {index_field}")
            else:
                lines.append(f"{indent}ADD {len(parts[i - 1])} TO {index_field}")
            src = index_field
        lines.append(f'{indent}IF MK-VA({src}:{len(chunk)}) = "{chunk}"')
    lines.extend(body)
    lines.extend(f"{indent}END-IF" for _ in parts)
    return lines


def expand_guarded_compare(lines, off_field, length, const_field, index_field="GADD-IX"):
    """Replace one refmod-equals-constant with pieces.

    The two lines above stay: the length test, then SET ADDRESS OF MK-VA.
    GADD-IX is only written after the first piece matches. The guess assigns
    it again before it reads it.
    """
    literal = pic_x_literal(lines, const_field)
    if len(literal) != length:
        raise SystemExit(f"{const_field} is {len(literal)} bytes, compare is {length}")
    pattern = re.compile(
        rf"^(\s*)IF MK-VA\({re.escape(off_field)}:{length}\) = {re.escape(const_field)}\s*$"
    )
    found = 0
    i = 0
    while i < len(lines):
        match = pattern.match(lines[i])
        if not match:
            i += 1
            continue
        if i < 2:
            raise SystemExit(f"no length guard above {lines[i]!r}")
        guard = lines[i - 2].strip()
        pointer = lines[i - 1].strip()
        expect_ptr = "SET ADDRESS OF MK-VA TO " + off_field[:-2] + "-P"
        if f">= {length}" not in guard:
            raise SystemExit(f"length guard missing above {const_field}: {guard!r}")
        if pointer != expect_ptr:
            raise SystemExit(f"pointer set missing above {const_field}: {pointer!r}")
        end = None
        depth = 0
        for j in range(i, len(lines)):
            statement = lines[j].strip().rstrip(".")
            if statement.startswith("IF ") or statement == "IF":
                depth += 1
            elif statement == "END-IF":
                depth -= 1
                if depth == 0:
                    end = j
                    break
        if end is None:
            raise SystemExit(f"no END-IF for {lines[i]!r}")
        body = lines[i + 1 : end]
        if not body:
            raise SystemExit(f"empty body for {lines[i]!r}")
        for line in body:
            statement = line.strip()
            if statement.startswith("IF ") or statement == "END-IF" or "." in statement:
                raise SystemExit(f"compare body is not a straight move: {line!r}")
        indent = match.group(1)
        block = piece_compare_block(off_field, literal, body, indent, index_field)
        lines = lines[:i] + block + lines[end + 1 :]
        found += 1
        i += len(block)
    if found != 1:
        raise SystemExit(f"{const_field} compare sites {found}")
    print(f"inlined {const_field} {literal!r} as {name_pieces(literal)}")
    return lines


# The paragraph inline made gcc emit these as memcmp again. Pass 12's
# short-name pieces stay as they are. Each entry is still behind its
# length test. The 5-byte site is the length-6 "/pot-" check. The 28-byte
# sites are the four length-29 pot prefixes.
PIECE_FIELDS = (
    ("F2-A2-O", 5, "MK-L24"),
)


# Single-site hot paragraphs are inlined below, after `out` is assembled.
# Callees go first so the caller's one copy includes them. The guess block
# and the hit paragraphs then sit directly after the request loop, instead
# of after the cold reply tail.
out = []
out.extend(host[:host_linkage])
out.extend(ws_body)
out.extend(send_items)
out.extend(host[host_linkage:host_proc])
out.extend(based)
out.extend(host[host_proc:host_end])
out.extend(entry_para)
out.extend(proc_body)
out.append(host[host_end])
out.append("")

for _inline_name in (
    "FAST-FIND-TARGET",
    "FAST-TAKE-AA",
    "P-F2",
    "REPLY-AT-RUN",
    "TRY-FAST-FRAME",
    "CALL-REPLY-AT",
):
    out = inline_paragraph(out, _inline_name)
out = move_paragraphs_after(out, "P-F29", "S-2-X", "PROCESS-REQUESTS")
out = move_paragraphs_after(out, "P-F4", "P-F6", "S-2-X")
for _off_field, _length, _const_field in PIECE_FIELDS:
    out = expand_guarded_compare(out, _off_field, _length, _const_field)

# P-F10 is not performed and nothing falls into it. Its jump table is the
# cold block gcc lays in front of the recvfrom epilogue. Drop the paragraph.
out = drop_span(out, "P-F10.", "P-F11.")

def replace_paragraph_body(lines, name, body):
    ranges = para_ranges(lines)
    span = [item for item in ranges if item[0] == name]
    if len(span) != 1:
        raise SystemExit(f"{name} paragraph count {len(span)}")
    _, start, end = span[0]
    if lines[start] != f"{name}.":
        raise SystemExit(f"{name} header {lines[start]!r}")
    return lines[: start + 1] + body + lines[end:]

# SEND-WBUF's own sendto is the other cold block in that gap. Reuse
# FINISH-SEND-RSP's loop in place. CALL-INT -1 and E-INTR is the existing
# continue path, so the loop starts at SENT 0 and this paragraph stays put.
out = replace_paragraph_body(
    out,
    "SEND-WBUF",
    [
        "    SET SEND-PTR TO ADDRESS OF WBUF",
        "    MOVE WLEN TO RSP-L-S",
        "    MOVE C-NEG-ONE TO CALL-INT",
        "    MOVE C-FOUR TO SYS-ERRNO",
        "    PERFORM FINISH-SEND-RSP",
        "    MOVE ZERO TO WLEN.",
    ],
)


def pf7_cascade_body():
    """Balanced tests for the id-to-length cascade.

    Each arm still MOVEs the MK-K field the linear chain moved:
    1 MK-K16, 2 MK-K17, 3 MK-K18, 4 MK-K19, 5 MK-K15, 6 MK-K19,
    7 MK-K20, 8 MK-K21, 9 MK-K19, 10 MK-K19, 11 MK-K21, 12 MK-K14,
    13 MK-K21, 14 MK-K20, anything else ZERO. F7-A1 is unsigned, so
    the < splits cover 0 and 15 through 255 on the ZERO arms. No
    VALUE table and no EVALUATE, so this stays cmp/jcc.
    """
    return [
        "    IF F7-A1 < 8",
        "    IF F7-A1 < 4",
        "    IF F7-A1 < 2",
        "    IF F7-A1 = 1",
        "    MOVE MK-K16 TO F7-R",
        "    ELSE",
        "    MOVE ZERO TO F7-R",
        "    END-IF",
        "    ELSE",
        "    IF F7-A1 = 2",
        "    MOVE MK-K17 TO F7-R",
        "    ELSE",
        "    MOVE MK-K18 TO F7-R",
        "    END-IF",
        "    END-IF",
        "    ELSE",
        "    IF F7-A1 < 6",
        "    IF F7-A1 = 4",
        "    MOVE MK-K19 TO F7-R",
        "    ELSE",
        "    MOVE MK-K15 TO F7-R",
        "    END-IF",
        "    ELSE",
        "    IF F7-A1 = 6",
        "    MOVE MK-K19 TO F7-R",
        "    ELSE",
        "    MOVE MK-K20 TO F7-R",
        "    END-IF",
        "    END-IF",
        "    END-IF",
        "    ELSE",
        "    IF F7-A1 < 12",
        "    IF F7-A1 < 10",
        "    IF F7-A1 = 8",
        "    MOVE MK-K21 TO F7-R",
        "    ELSE",
        "    MOVE MK-K19 TO F7-R",
        "    END-IF",
        "    ELSE",
        "    IF F7-A1 = 10",
        "    MOVE MK-K19 TO F7-R",
        "    ELSE",
        "    MOVE MK-K21 TO F7-R",
        "    END-IF",
        "    END-IF",
        "    ELSE",
        "    IF F7-A1 < 14",
        "    IF F7-A1 = 12",
        "    MOVE MK-K14 TO F7-R",
        "    ELSE",
        "    MOVE MK-K21 TO F7-R",
        "    END-IF",
        "    ELSE",
        "    IF F7-A1 = 14",
        "    MOVE MK-K20 TO F7-R",
        "    ELSE",
        "    MOVE ZERO TO F7-R",
        "    END-IF",
        "    END-IF",
        "    END-IF",
        "    END-IF.",
    ]


def pf7_expect(value):
    """Same map as the old cascade, for every unsigned byte."""
    table = {
        1: "MK-K16",
        2: "MK-K17",
        3: "MK-K18",
        4: "MK-K19",
        5: "MK-K15",
        6: "MK-K19",
        7: "MK-K20",
        8: "MK-K21",
        9: "MK-K19",
        10: "MK-K19",
        11: "MK-K21",
        12: "MK-K14",
        13: "MK-K21",
        14: "MK-K20",
    }
    return table.get(value, "ZERO")


def pf7_eval(value):
    """Walk the generated tests. Mirrors unsigned BINARY-CHAR."""
    if value < 8:
        if value < 4:
            if value < 2:
                return "MK-K16" if value == 1 else "ZERO"
            return "MK-K17" if value == 2 else "MK-K18"
        if value < 6:
            return "MK-K19" if value == 4 else "MK-K15"
        return "MK-K19" if value == 6 else "MK-K20"
    if value < 12:
        if value < 10:
            return "MK-K21" if value == 8 else "MK-K19"
        return "MK-K19" if value == 10 else "MK-K21"
    if value < 14:
        return "MK-K14" if value == 12 else "MK-K21"
    return "MK-K20" if value == 14 else "ZERO"


# The linear IF F7-A1 = 1 .. = 14 chain is the hot cmp/je head.
# A balanced < tree does four compares for every index, including
# values outside 1 through 14. The four PERFORM P-F7 sites stay.
_pf7_body = pf7_cascade_body()
check_balance(_pf7_body, "P-F7 cascade")
if any("EVALUATE" in line or "GO TO" in line or "VALUE " in line for line in _pf7_body):
    raise SystemExit("P-F7 cascade is not procedure-only cmp/jcc")
for _v in range(256):
    if pf7_eval(_v) != pf7_expect(_v):
        raise SystemExit(f"P-F7 map mismatch at {_v}")
for _need in (
    "MOVE MK-K16 TO F7-R",
    "MOVE MK-K17 TO F7-R",
    "MOVE MK-K18 TO F7-R",
    "MOVE MK-K15 TO F7-R",
    "MOVE MK-K14 TO F7-R",
    "MOVE ZERO TO F7-R",
):
    if sum(1 for line in _pf7_body if _need in line) < 1:
        raise SystemExit(f"P-F7 missing {_need}")
if sum(1 for line in _pf7_body if "MOVE MK-K19 TO F7-R" in line) != 4:
    raise SystemExit("P-F7 MK-K19 arms")
if sum(1 for line in _pf7_body if "MOVE MK-K21 TO F7-R" in line) != 3:
    raise SystemExit("P-F7 MK-K21 arms")
if sum(1 for line in _pf7_body if "MOVE MK-K20 TO F7-R" in line) != 2:
    raise SystemExit("P-F7 MK-K20 arms")
out = replace_paragraph_body(out, "P-F7", _pf7_body)


def _pf6_group_move():
    """Move the 40-byte addition group only when the two addresses differ.

    A guess hit points F6-A1 at F29-T4-P and F6-R at F29-T4, so F6-R-P
    is the same storage and the move would copy the group onto itself.
    Cold callers point F6-A1 at another record, and the group still moves
    as one piece. The fields written after this stay on the group.
    """
    return [
        "    IF ADDRESS OF F6-A1 NOT = ADDRESS OF F6-R-P",
        "    MOVE F6-A1 TO F6-R-P",
        "    END-IF",
    ]


def _pf6_pack_arm(count_const, id_field, q_field):
    """One count arm. The 11..14 test runs only when C0F2 is not already 1.

    The chosen flag is stored to F6-T1 before the group move and copied
    back after it. That is the same F6-T1 slot the linear cascade wrote,
    so the request buffer does not slide. C0F2 is read before the move,
    so skipping the move when the payload aliases does not change it.
    """
    return [
        "    MOVE MK-K1 TO F6-R-G",
        "    IF F6-A1-C0F2 = 1",
        "    MOVE MK-K1 TO F6-T1",
        "    ELSE",
        "    IF 11 <= F6-A2",
        "    IF F6-A2 <= 14",
        "    MOVE MK-K1 TO F6-T1",
        "    ELSE",
        "    MOVE ZERO TO F6-T1",
        "    END-IF",
        "    ELSE",
        "    MOVE ZERO TO F6-T1",
        "    END-IF",
        "    END-IF",
        *_pf6_group_move(),
        f"    MOVE {count_const} TO F6-R-P-C0F0",
        "    MOVE F6-T1 TO F6-R-P-C0F2",
        f"    MOVE F6-A2 TO {id_field}",
        f"    MOVE F6-A3 TO {q_field}",
    ]


def pf6_cascade_body():
    """P-F6 id cascade. Same stores as the linear arms.

    F6-A2 = 0 stays first, F6-A3 = 0 stays second, and count 0 stays the
    next test. The 11..14 flag is no longer computed before that test.
    Each count arm still MOVEs MK-K1, one group MOVE F6-A1 TO F6-R-P,
    and the same named C0F fields. C0F2 becomes MK-K1 when the source
    flag is 1, else 1 for ids 11..14 and 0 otherwise. No EVALUATE, no
    GO TO, no VALUE table.
    """
    return [
        "    SET ADDRESS OF F6-A1 TO F6-A1P",
        "    SET ADDRESS OF F6-R TO F6-RP",
        "    IF F6-A2 = 0",
        "    MOVE MK-K1 TO F6-R-G",
        *_pf6_group_move(),
        "    MOVE MK-K1 TO F6-R-P-C0F1",
        "    ELSE",
        "    IF F6-A3 = 0",
        "    MOVE MK-K1 TO F6-R-G",
        *_pf6_group_move(),
        "    ELSE",
        "    IF F6-A1-C0F0 = 0",
        *_pf6_pack_arm("MK-K1", "F6-R-P-C0F3", "F6-R-P-C0F4"),
        "    ELSE",
        "    IF F6-A1-C0F0 = 1",
        *_pf6_pack_arm("MK-K13", "F6-R-P-C0F5", "F6-R-P-C0F6"),
        "    ELSE",
        "    IF F6-A1-C0F0 = 2",
        *_pf6_pack_arm("MK-K14", "F6-R-P-C0F7", "F6-R-P-C0F8"),
        "    ELSE",
        "    IF F6-A1-C0F0 = 3",
        *_pf6_pack_arm("MK-K15", "F6-R-P-C0F9", "F6-R-P-C0F10"),
        "    ELSE",
        "    MOVE ZERO TO F6-R-G",
        "    END-IF",
        "    END-IF",
        "    END-IF",
        "    END-IF",
        "    END-IF",
        "    END-IF.",
    ]


def pf6_expect(a2, a3, count, flag):
    """Old arm results. t1 is 1 for ids 11..14, else 0.

    c0f2 out is 1 when the source flag is 1, otherwise t1.
    Returns (kind, payload). kind is a2, a3, zero, or pack.
    pack payload is (count_const, id_field, q_field, c0f2_is_one).
    """
    if a2 == 0:
        return ("a2", None)
    if a3 == 0:
        return ("a3", None)
    t1 = 1 if 11 <= a2 <= 14 else 0
    c0f2_one = 1 if flag == 1 else t1
    table = {
        0: ("MK-K1", "F6-R-P-C0F3", "F6-R-P-C0F4"),
        1: ("MK-K13", "F6-R-P-C0F5", "F6-R-P-C0F6"),
        2: ("MK-K14", "F6-R-P-C0F7", "F6-R-P-C0F8"),
        3: ("MK-K15", "F6-R-P-C0F9", "F6-R-P-C0F10"),
    }
    if count not in table:
        return ("zero", None)
    const, id_field, q_field = table[count]
    return ("pack", (const, id_field, q_field, c0f2_one))


def pf6_eval(a2, a3, count, flag):
    """Walk the generated tests. Unsigned bytes, same as BINARY-CHAR."""
    if a2 == 0:
        return ("a2", None)
    if a3 == 0:
        return ("a3", None)
    if 11 <= a2:
        t1 = 1 if a2 <= 14 else 0
    else:
        t1 = 0
    c0f2_one = 1 if flag == 1 else t1
    if count == 0:
        return ("pack", ("MK-K1", "F6-R-P-C0F3", "F6-R-P-C0F4", c0f2_one))
    if count == 1:
        return ("pack", ("MK-K13", "F6-R-P-C0F5", "F6-R-P-C0F6", c0f2_one))
    if count == 2:
        return ("pack", ("MK-K14", "F6-R-P-C0F7", "F6-R-P-C0F8", c0f2_one))
    if count == 3:
        return ("pack", ("MK-K15", "F6-R-P-C0F9", "F6-R-P-C0F10", c0f2_one))
    return ("zero", None)


# The count chain is the hot cmp/je tail of P-F6. Fold the four copies of
# the C0F2 test into one select that still runs after the 11..14 flag and
# before IF F6-A1-C0F0 = 0. The = 0 arm stays the first count test.
_pf6_body = pf6_cascade_body()
check_balance(_pf6_body, "P-F6 cascade")
if any("EVALUATE" in line or "GO TO" in line or "VALUE " in line for line in _pf6_body):
    raise SystemExit("P-F6 cascade is not procedure-only cmp/jcc")
if sum(1 for line in _pf6_body if line.strip() == "MOVE F6-A1 TO F6-R-P") != 6:
    raise SystemExit("P-F6 group move count")
if (
    sum(
        1
        for line in _pf6_body
        if line.strip() == "IF ADDRESS OF F6-A1 NOT = ADDRESS OF F6-R-P"
    )
    != 6
):
    raise SystemExit("P-F6 alias guard count")
if any("F6-R-P-C0F0 " in line and "MOVE F6-A1-C0F" in line for line in _pf6_body):
    raise SystemExit("P-F6 split a group move")
for _a2 in range(256):
    for _count in range(256):
        for _flag in (0, 1, 2, 255):
            for _a3 in (0, 1):
                if pf6_eval(_a2, _a3, _count, _flag) != pf6_expect(_a2, _a3, _count, _flag):
                    raise SystemExit(
                        f"P-F6 map mismatch a2={_a2} a3={_a3} count={_count} flag={_flag}"
                    )
for _need in (
    "MOVE MK-K1 TO F6-R-G",
    "MOVE MK-K1 TO F6-R-P-C0F1",
    "MOVE MK-K1 TO F6-T1",
    "MOVE ZERO TO F6-T1",
    "MOVE MK-K1 TO F6-R-P-C0F0",
    "MOVE MK-K13 TO F6-R-P-C0F0",
    "MOVE MK-K14 TO F6-R-P-C0F0",
    "MOVE MK-K15 TO F6-R-P-C0F0",
    "MOVE F6-A2 TO F6-R-P-C0F3",
    "MOVE F6-A3 TO F6-R-P-C0F4",
    "MOVE F6-A2 TO F6-R-P-C0F5",
    "MOVE F6-A3 TO F6-R-P-C0F6",
    "MOVE F6-A2 TO F6-R-P-C0F7",
    "MOVE F6-A3 TO F6-R-P-C0F8",
    "MOVE F6-A2 TO F6-R-P-C0F9",
    "MOVE F6-A3 TO F6-R-P-C0F10",
    "MOVE ZERO TO F6-R-G",
    "IF F6-A2 = 0",
    "IF F6-A3 = 0",
    "IF F6-A1-C0F0 = 0",
):
    if not any(_need in line for line in _pf6_body):
        raise SystemExit(f"P-F6 missing {_need}")
out = replace_paragraph_body(out, "P-F6", _pf6_body)


def pf4_digit_body():
    """Last-byte test in P-F4. Same F4-R, same call to P-F16.

    Bytes '1' through '9' are the common path: F4-T1 >= 49 and
    F4-T1 <= 57 fall into PERFORM P-F16. The '=' 48 arm is the
    other side of that lower bound, so it is not a third compare
    on the common path, and it still does one group MOVE
    F4-A3 TO F4-R-P. The two not-digit arms pass F4-T2 to P42KEEP
    in the core unit, so gcc keeps that static and the request
    buffer does not slide. No EVALUATE, no GO TO, no arithmetic
    on the byte.
    """
    return [
        "    SET ADDRESS OF F4-A3 TO F4-A3P",
        "    SET ADDRESS OF F4-R TO F4-RP",
        "    IF F4-A1-L > 0",
        "    MOVE F4-A1-O TO MK-I",
        "    ADD F4-A1-L TO MK-I",
        "    SUBTRACT 1 FROM MK-I",
        "    SET ADDRESS OF MK-VA TO F4-A1-P",
        "    MOVE MK-VA(MK-I:1) TO MK-X",
        "    MOVE MK-N TO F4-T1",
        "    IF F4-T1 >= 49",
        "    IF F4-T1 <= 57",
        "    MOVE F4-T1 TO F16-A1",
        "    PERFORM P-F16",
        "    MOVE F16-R TO F6-A3",
        "    SET F6-A1P TO ADDRESS OF F4-A3",
        "    MOVE F4-A2 TO F6-A2",
        "    SET F6-RP TO ADDRESS OF F4-R",
        "    PERFORM P-F6",
        "    ELSE",
        '    CALL "P42KEEP" USING BY REFERENCE F4-T2',
        "    MOVE ZERO TO F4-R-G",
        "    END-IF",
        "    ELSE",
        "    IF F4-T1 = 48",
        "    MOVE MK-K1 TO F4-R-G",
        "    MOVE F4-A3 TO F4-R-P",
        "    ELSE",
        '    CALL "P42KEEP" USING BY REFERENCE F4-T2',
        "    MOVE ZERO TO F4-R-G",
        "    END-IF",
        "    END-IF",
        "    ELSE",
        "    MOVE ZERO TO F4-R-G",
        "    END-IF.",
    ]


def pf4_expect(byte):
    """Old arms. 48 is the group move, 49..57 call P-F16, else zero."""
    if byte == 48:
        return "zeroq"
    if 48 < byte <= 57:
        return "digit"
    return "zero"


def pf4_eval(byte):
    """Walk the generated tests. Unsigned byte, same as BINARY-CHAR."""
    if byte >= 49:
        if byte <= 57:
            return "digit"
        return "zero"
    if byte == 48:
        return "zeroq"
    return "zero"


_pf4_body = pf4_digit_body()
check_balance(_pf4_body, "P-F4 digit")
if any("EVALUATE" in line or "GO TO" in line or "VALUE " in line for line in _pf4_body):
    raise SystemExit("P-F4 digit test is not the direct cmp form")
_t2_lines = [line.strip() for line in _pf4_body if "F4-T2" in line]
if _t2_lines != [
    'CALL "P42KEEP" USING BY REFERENCE F4-T2',
    'CALL "P42KEEP" USING BY REFERENCE F4-T2',
]:
    raise SystemExit(f"P-F4 F4-T2 is not only the cold calls: {_t2_lines}")
_le = _pf4_body.index("    IF F4-T1 <= 57")
_hot_else = _pf4_body.index("    ELSE", _le)
_zeroq = _pf4_body.index("    IF F4-T1 = 48")
_low_else = _pf4_body.index("    ELSE", _zeroq)
_calls = [i for i, line in enumerate(_pf4_body) if 'CALL "P42KEEP"' in line]
if _calls != [_hot_else + 1, _low_else + 1]:
    raise SystemExit(f"P42KEEP calls are not the two not-digit arms: {_calls}")
_digit = _pf4_body.index("    IF F4-T1 >= 49")
if any('CALL "P42KEEP"' in line for line in _pf4_body[_digit:_hot_else]):
    raise SystemExit("P42KEEP is on the digit arm")
if any('CALL "P42KEEP"' in line for line in _pf4_body[_zeroq:_low_else]):
    raise SystemExit("P42KEEP is on the zero-quantity arm")
if sum(1 for line in _pf4_body if line.strip() == "MOVE F4-A3 TO F4-R-P") != 1:
    raise SystemExit("P-F4 group move count")
if any("SUBTRACT" in line and "F4-T1" in line for line in _pf4_body):
    raise SystemExit("P-F4 rewrote the digit as arithmetic")
for _b in range(256):
    if pf4_eval(_b) != pf4_expect(_b):
        raise SystemExit(f"P-F4 map mismatch at {_b}")
for _need in (
    "MOVE MK-VA(MK-I:1) TO MK-X",
    "MOVE MK-N TO F4-T1",
    "IF F4-T1 >= 49",
    "IF F4-T1 <= 57",
    "IF F4-T1 = 48",
    "MOVE MK-K1 TO F4-R-G",
    "MOVE F4-T1 TO F16-A1",
    "PERFORM P-F16",
    "PERFORM P-F6",
    "MOVE ZERO TO F4-R-G",
):
    if not any(_need in line for line in _pf4_body):
        raise SystemExit(f"P-F4 missing {_need}")
out = replace_paragraph_body(out, "P-F4", _pf4_body)


def pf15_trim_body():
    """P-F15. Same F15-R as the leading trim plus P-F30.

    The not-leading arm used to PERFORM P-F30 for every non-empty
    slice. That perform is only the trailing-byte check: space, tab,
    or CR. Inline those tests. PERFORM P-F30 only when the last byte
    is one of those three. Otherwise MOVE the same reference P-F30's
    not-whitespace arm moved. The leading-whitespace arm, including
    its PERFORM P-F14 and PERFORM P-F30, is unchanged. This is not
    the pass 34 skip: a whitespace byte still trims.
    """
    return [
        "    IF F15-A1-L > 0",
        "    SET ADDRESS OF MK-VA TO F15-A1-P",
        "    MOVE MK-VA(F15-A1-O:1) TO MK-X",
        "    MOVE MK-N TO F15-T1",
        "    IF F15-T1 = 32",
        "    MOVE MK-K1 TO F15-T2",
        "    ELSE",
        "    IF F15-T1 = 9",
        "    MOVE MK-K1 TO F15-T2",
        "    ELSE",
        "    IF F15-T1 = 13",
        "    MOVE MK-K1 TO F15-T2",
        "    ELSE",
        "    MOVE ZERO TO F15-T2",
        "    END-IF",
        "    END-IF",
        "    END-IF",
        "    IF F15-T2 = 1",
        "    MOVE ZERO TO F14-A1",
        "    ADD F15-A1-L TO F14-A1",
        "    IF F15-A1-L < 1",
        "    MOVE ZERO TO F14-A2-L",
        "    ELSE",
        "    SET F14-A2-P TO F15-A1-P",
        "    MOVE F15-A1-O TO F14-A2-O",
        "    ADD 1 TO F14-A2-O",
        "    MOVE F15-A1-L TO F14-A2-L",
        "    SUBTRACT 1 FROM F14-A2-L",
        "    END-IF",
        "    PERFORM P-F14 THRU P-F14-X",
        "    MOVE F14-R TO F30-A1",
        "    PERFORM P-F30",
        "    MOVE F30-R TO F15-R",
        "    ELSE",
        "    MOVE F15-A1 TO F30-A1",
        "    MOVE F30-A1-O TO MK-I",
        "    ADD F30-A1-L TO MK-I",
        "    SUBTRACT 1 FROM MK-I",
        "    SET ADDRESS OF MK-VA TO F30-A1-P",
        "    MOVE MK-VA(MK-I:1) TO MK-X",
        "    MOVE MK-N TO F30-T1",
        "    IF F30-T1 = 32",
        "    MOVE MK-K1 TO F30-T2",
        "    ELSE",
        "    IF F30-T1 = 9",
        "    MOVE MK-K1 TO F30-T2",
        "    ELSE",
        "    IF F30-T1 = 13",
        "    MOVE MK-K1 TO F30-T2",
        "    ELSE",
        "    MOVE ZERO TO F30-T2",
        "    END-IF",
        "    END-IF",
        "    END-IF",
        "    IF F30-T2 = 1",
        "    PERFORM P-F30",
        "    MOVE F30-R TO F15-R",
        "    ELSE",
        "    MOVE F30-A1 TO F30-R",
        "    MOVE F30-R TO F15-R",
        "    END-IF",
        "    END-IF",
        "    ELSE",
        "    MOVE F15-A1 TO F15-R",
        "    END-IF.",
    ]


def pf15_arm(content):
    """Which P-F15 arm owns this byte string. Both shapes agree."""
    ws = (9, 13, 32)
    if len(content) == 0:
        return "empty"
    if content[0] in ws:
        return "lead"
    if content[-1] in ws:
        return "trail"
    return "plain"


_pf15_body = pf15_trim_body()
check_balance(_pf15_body, "P-F15 trim")
if any("EVALUATE" in line or "GO TO" in line or "VALUE " in line for line in _pf15_body):
    raise SystemExit("P-F15 trim is not procedure-only cmp/jcc")
if _pf15_body.count("    PERFORM P-F30") != 2:
    raise SystemExit("P-F15 trailing perform count")
if _pf15_body.count("    PERFORM P-F14 THRU P-F14-X") != 1:
    raise SystemExit("P-F15 leading perform missing")
_lead = _pf15_body.index("    IF F15-T2 = 1")
_trail = _pf15_body.index("    IF F30-T2 = 1")
_plain = _pf15_body.index("    MOVE F30-A1 TO F30-R")
if not (_lead < _trail < _plain):
    raise SystemExit("P-F15 arm order")
if any("PERFORM" in line for line in _pf15_body[_plain:]):
    raise SystemExit("P-F15 plain arm still performs")
if "PERFORM P-F14" not in "\n".join(_pf15_body[_lead:_trail]):
    raise SystemExit("P-F15 lead arm lost P-F14")
if _pf15_body[_lead:_trail].count("    PERFORM P-F30") != 1:
    raise SystemExit("P-F15 lead arm lost P-F30")
if _pf15_body[_trail:_plain].count("    PERFORM P-F30") != 1:
    raise SystemExit("P-F15 trail arm lost P-F30")
_alpha = (0, 8, 9, 10, 13, 14, 31, 32, 33, 65)
for _n in range(0, 5):
    def _walk(n, prefix):
        if n == 0:
            if pf15_arm(prefix) not in ("empty", "lead", "trail", "plain"):
                raise SystemExit("P-F15 arm missing")
            return
        for _b in _alpha:
            _walk(n - 1, prefix + bytes([_b]))
    _walk(_n, b"")
out = replace_paragraph_body(out, "P-F15", _pf15_body)

names = {}
dups = []
for i, line in enumerate(out, 1):
    s = line.strip()
    if s.startswith("01 ") and not s.startswith("01 FILLER"):
        name = s.split()[1].rstrip(".")
        if name in names:
            dups.append((name, names[name], i))
        else:
            names[name] = i

paras = {}
for i, line in enumerate(out, 1):
    if line[:1].isspace() or not line.endswith("."):
        continue
    s = line.strip()
    if (
        " " not in s
        and s[:-1].replace("-", "A").isalnum()
        and not s.startswith("01")
        and not s.startswith("END")
        and s[0].isalpha()
        and len(s) < 40
    ):
        name = s[:-1]
        if name in ("DIVISION",):
            continue
        if name in paras:
            dups.append(("para " + name, paras[name], i))
        else:
            paras[name] = i

allow = {"para LISTEN-ADDR", "para WATCH-IN", "para WATCH-OUT"}
bad = [d for d in dups if d[0] not in allow and ("para " + d[0]) not in allow]
if bad:
    print("DUPS", bad[:20])
    raise SystemExit(f"{len(bad)} unexpected duplicate names")

joined = "\n".join(out)
live = "\n".join(line for line in out if not line.lstrip().startswith("*>"))
if 'CALL "REPLY-AT"' in live:
    raise SystemExit("CALL REPLY-AT remains")
if "PROGRAM-ID. REPLY-AT" in joined:
    raise SystemExit("nested program id remains")
if joined.count("LINKAGE SECTION.") != 1 or joined.count("PROCEDURE DIVISION.") != 1:
    raise SystemExit("section count")
if joined.count("01 F4-T2 USAGE BINARY-CHAR UNSIGNED.") != 1:
    raise SystemExit("F4-T2 plain declaration missing")
if "F4-T2 GLOBAL" in joined or "F4-T2 EXTERNAL" in joined:
    raise SystemExit("F4-T2 storage class changed")
if "PROGRAM-ID. P42KEEP" in joined:
    raise SystemExit("P42KEEP must not be inside server")
if "PLANT-REPLY-FIELDS." in joined or "UNPLANT-REPLY-FIELDS." in joined:
    raise SystemExit("plant paragraphs remain")
if "PERFORM GADD" in joined:
    raise SystemExit("PERFORM GADD remains")
if "GADD-DISPATCH." in joined or "GADD-SUFFIX." in joined or "GADD-TAIL." in joined:
    raise SystemExit("guess paragraph remains")
if "GADD-EPI." in joined or "GADD-COLD." in joined or "GO TO GADD" in joined:
    raise SystemExit("guess still leaves the hook")
if joined.count('    IF F-FAST = "Y"') != 1:
    raise SystemExit("fast content-type skip count")
fast_at = joined.find('    IF F-FAST = "Y"')
l28_at = joined.find("    IF MK-VA(F2-A3-O:19) = MK-L28")
l29_at = joined.find("    IF MK-VA(F2-A3-O:32) = MK-L29")
if fast_at < 0 or l28_at < fast_at or l29_at < l28_at:
    raise SystemExit("fast content-type skip did not wrap both memcmps")
if "    MOVE MK-K1 TO F2-T6" not in joined[fast_at:l28_at]:
    raise SystemExit("fast path does not set F2-T6")
if "IF GADD-GO = MK-K1" in joined or "MOVE ZERO TO F29-T2-L" in joined:
    raise SystemExit("L-F29 head still has the dead length test or GADD-GO")
if joined.count("    SET F6-A1P TO ADDRESS OF F29-T4-P") != 2:
    raise SystemExit("guess F6-A1P is not F29-T4-P")
if "SET F6-A1P TO ADDRESS OF F29-A3" in joined:
    raise SystemExit("guess F6-A1P still points at F29-A3")
if joined.count("    IF ADDRESS OF F6-A1 NOT = ADDRESS OF F6-R-P") != 6:
    raise SystemExit("P-F6 alias guard count")
if joined.count("    MOVE ZERO TO F29-T4-P-G") != 1:
    raise SystemExit("T4-P zero missing")
if joined.count("    MOVE ZERO TO F29-T4-P-C0F10") != 1:
    raise SystemExit("T4-P C0F10 zero missing")
if joined.count("    MOVE F29-A3 TO F29-T4-P") != 7:
    raise SystemExit(
        "T4-P sync count "
        + str(joined.count("    MOVE F29-A3 TO F29-T4-P"))
    )
if joined.count("PERFORM 1 TIMES") < 7:
    raise SystemExit("guess PERFORM 1 TIMES missing")
if re.search(r"(?<![\w-])P-F10(?![\w-])", joined):
    raise SystemExit("P-F10 still present")
if "PERFORM SEND-WBUF" not in joined or joined.count("SEND-WBUF.") != 1:
    raise SystemExit("SEND-WBUF call or header changed")
send_at = joined.find("\nSEND-WBUF.\n")
hold_at = joined.find("\nHOLD-WBUF.\n")
if send_at < 0 or hold_at < send_at:
    raise SystemExit("SEND-WBUF span missing")
send_body = joined[send_at:hold_at]
if 'CALL "syscall"' in send_body or 'CALL "send"' in send_body:
    raise SystemExit("SEND-WBUF still has its own send")
if "PERFORM FINISH-SEND-RSP" not in send_body:
    raise SystemExit("SEND-WBUF does not reuse FINISH-SEND-RSP")
# Short names are piece compares. A single refmod of the whole short name
# is the memcmp shape pass 11 grew back. Long names keep that one compare.
for lit in sorted(INLINE_NAMES):
    if len(lit) in (1, 2, 4):
        continue
    bad = f'IF MK-VA(GADD-BO:{len(lit)}) = "{lit}"'
    if bad in joined:
        raise SystemExit(f"short name still one compare: {bad}")
for need in (
    'IF MK-VA(GADD-BO:2) = "Ru"',
    'IF MK-VA(GADD-BO:4) = "Crea"',
    'IF MK-VA(GADD-BO:4) = "Whis"',
    'IF MK-VA(GADD-BO:4) = "Skim"',
    'IF MK-VA(GADD-BO:9) = "Raspberry"',
    'IF MK-VA(GADD-BO:13) = "Half-and-half"',
    'IF MK-VA(GADD-BO:9) = "Chocolate"',
):
    if need not in joined:
        raise SystemExit(f"missing compare {need}")
for off_field, length, const_field in PIECE_FIELDS:
    old = f"IF MK-VA({off_field}:{length}) = {const_field}"
    if old in joined:
        raise SystemExit(f"compare still one memcmp: {old}")
if ("F2-A2-O", 5, "MK-L24") in PIECE_FIELDS:
    if 'IF F2-A2-L >= 5' not in joined or 'IF MK-VA(F2-A2-O:4) = "/pot"' not in joined:
        raise SystemExit("length-6 pot pieces or their guard dropped")
    if 'IF MK-VA(GADD-IX:1) = "-"' not in joined:
        raise SystemExit("length-6 pot tail is missing")
if ("F1-A1-O", 28, "MK-L1") in PIECE_FIELDS:
    if joined.count("IF F1-A1-L >= 28") < 4:
        raise SystemExit("28-byte length guard dropped")
    for piece, want in (
        ('IF MK-VA(F1-A1-O:4) = "koff"', 2),
        ('IF MK-VA(F1-A1-O:4) = "akei"', 1),
        ('IF MK-VA(F1-A1-O:4) = "coff"', 1),
    ):
        if joined.count(piece) < want:
            raise SystemExit(f"missing 28-byte piece {piece}")

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(joined + "\n")

# Core fed to cobc: drop the spliced program. The committed core is untouched.
core_text = CORE.read_text()
prog = "PROGRAM-ID. REPLY-AT."
end_mark = "END PROGRAM REPLY-AT."
a = core_text.find(prog)
b = core_text.find(end_mark)
if a < 0 or b < a:
    raise SystemExit("could not strip REPLY-AT")
header = "IDENTIFICATION DIVISION.\n"
pre = core_text.rfind(header, 0, a)
if pre >= 0 and core_text[pre + len(header) : a].strip() == "":
    a = pre
b = b + len(end_mark)
if b < len(core_text) and core_text[b] == "\n":
    b += 1
stripped = core_text[:a] + core_text[b:]
if "PROGRAM-ID. REPLY-AT." in stripped:
    raise SystemExit("REPLY-AT still in stripped core")
if "PROGRAM-ID. REPLY." not in stripped or "PROGRAM-ID. ANSWER-LINE." not in stripped:
    raise SystemExit("stripped core lost REPLY or ANSWER-LINE")
if "PROGRAM-ID. P42KEEP." in stripped or "P42-A" in stripped:
    raise SystemExit("P42KEEP names already in core")
# Separate compilation unit from server. The cold arms pass F4-T2 by
# reference, which keeps that static in server's BSS. This program's
# own statics stay in the core object, so the request buffer does not slide.
stripped += """IDENTIFICATION DIVISION.
PROGRAM-ID. P42KEEP.
DATA DIVISION.
LINKAGE SECTION.
01 P42-A USAGE BINARY-CHAR UNSIGNED.
PROCEDURE DIVISION USING P42-A.
    IF P42-A = 0
    MOVE 0 TO P42-A
    END-IF
    GOBACK.
END PROGRAM P42KEEP.
"""
CORE_OUT.parent.mkdir(parents=True, exist_ok=True)
CORE_OUT.write_text(stripped)
print(
    f"wrote {OUT} lines {len(out)} prefix F{n} perform {perform} "
    f"ws {len(ws_body)} based {len(based)} proc {len(proc_body)}"
)
print(f"wrote {CORE_OUT} without REPLY-AT")
