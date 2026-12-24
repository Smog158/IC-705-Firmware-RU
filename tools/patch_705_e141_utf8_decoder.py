"""Create an experimental E141 ARM-main patch adding UTF-8 Cyrillic decoding.

Input must be the original European 705E141.dat. Output is a patched main-image
binary only, NOT an installable DAT. The patch preserves the Shift-JIS path for
all bytes except UTF-8 D0/D1 sequences and must be runtime-tested before use.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path

from tools.decode_705_main import decode_main

BASE = 0x20005000
SOURCE_SHA256 = "c6dcce4721b373bce1554abdc6a00d74726b4214f7d20e2e146577504b2692a9"
PATCH_SITE = 0x20144E08
CAVE = 0x20369A30
CAVE_END = 0x20369B2C
PATCH_BYTES = bytes.fromhex(
    # cmp r3,#D0; beq +4; cmp r3,#D1; beq +2;
    # orr r12,r1,r3; mov r3,#0; b 0x20144E10
    "d00053e3 0400000a d10053e3 0200000a "
    "03c081e1 0030a0e3 f06cf7ea "
    # UTF-8 second byte must be 0x80..0xBF
    "800051e3 0800003a c00051e3 0600002a "
    # codepoint = ((first & 0x1F) << 6) | (second & 0x3F)
    "1f0003e2 0003a0e1 3f1001e2 010080e1 "
    "00008de5 0200a0e3 fa6cf7ea "
    # Invalid UTF-8 falls back to original Shift-JIS decoder
    "0000a0e3 f16cf7ea"
)
PATCH_SITE_BRANCH = 0xEA089308
EXPECTED_SITE_WORD = 0xE181C403

def branch_target(address, word):
    imm = word & 0xFFFFFF
    if imm & 0x800000:
        imm -= 1 << 24
    return (address + 8 + (imm << 2)) & 0xFFFFFFFF

def branch_word(source, target):
    delta = target - (source + 8)
    if delta & 3 or not -(1 << 25) <= delta < (1 << 25):
        raise ValueError("A32 branch target out of range or unaligned")
    return 0xEA000000 | ((delta >> 2) & 0xFFFFFF)

def check_cave_unreferenced(main):
    """Reject the candidate cave if static A32/Thumb references point into it."""
    start, end = CAVE, CAVE_END

    # Absolute pointers, including unaligned data fields.
    for off in range(len(main) - 3):
        value, = struct.unpack_from("<I", main, off)
        if start <= value < end:
            raise ValueError(f"absolute pointer into candidate cave at 0x{BASE + off:08X}")

    # Aligned A32 direct branches and PC-relative LDR literals.
    for off in range(0, len(main) - 3, 4):
        word, = struct.unpack_from("<I", main, off)
        address = BASE + off
        if word & 0x0E000000 == 0x0A000000:
            target = branch_target(address, word)
            if start <= target < end:
                raise ValueError(f"A32 branch into candidate cave at 0x{address:08X}")
        if word & 0x0C5F0000 == 0x041F0000:
            displacement = word & 0xFFF
            target = address + 8 + (displacement if word & (1 << 23) else -displacement)
            if start <= target < end:
                raise ValueError(f"A32 literal load into candidate cave at 0x{address:08X}")

    # Thumb literal loads and short conditional/unconditional branches.
    for off in range(0, len(main) - 1, 2):
        half, = struct.unpack_from("<H", main, off)
        address = BASE + off
        if half & 0xF800 == 0x4800:
            target = ((address + 4) & ~3) + ((half & 0xFF) << 2)
            if start <= target < end:
                raise ValueError(f"Thumb literal load into candidate cave at 0x{address:08X}")
        if half & 0xF800 == 0xE000:
            imm = half & 0x7FF
            if imm & 0x400:
                imm -= 0x800
            target = address + 4 + (imm << 1)
            if start <= target < end:
                raise ValueError(f"Thumb branch into candidate cave at 0x{address:08X}")
        if half & 0xF000 == 0xD000 and ((half >> 8) & 0xF) < 0xE:
            imm = half & 0xFF
            if imm & 0x80:
                imm -= 0x100
            target = address + 4 + (imm << 1)
            if start <= target < end:
                raise ValueError(f"Thumb conditional branch into candidate cave at 0x{address:08X}")

def self_test():
    chars = "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯабвгдеёжзийклмнопрстуфхцчшщъыьэюя"
    for char in chars:
        raw = char.encode("utf-8")
        if len(raw) != 2 or raw[0] not in (0xD0, 0xD1) or not 0x80 <= raw[1] < 0xC0:
            raise ValueError(f"unexpected UTF-8 sequence for {char!r}: {raw.hex()}")
        codepoint = ((raw[0] & 0x1F) << 6) | (raw[1] & 0x3F)
        if codepoint != ord(char):
            raise ValueError(f"UTF-8 test failed for {char!r}")
    return len(chars)

def patch(dat):
    _boot, main, manifest = decode_main(dat)
    if manifest["main"]["sha256"] != SOURCE_SHA256:
        raise ValueError("input is not the verified original European E141 main image")
    site_off = PATCH_SITE - BASE
    cave_off = CAVE - BASE
    if struct.unpack_from("<I", main, site_off)[0] != EXPECTED_SITE_WORD:
        raise ValueError("unexpected instruction at UTF-8 hook site")
    if not CAVE <= CAVE + len(PATCH_BYTES) <= CAVE_END:
        raise ValueError("patch exceeds reserved candidate cave")
    if any(main[cave_off:cave_off + len(PATCH_BYTES)]):
        raise ValueError("candidate code cave is not zero-filled")
    check_cave_unreferenced(main)
    hook = branch_word(PATCH_SITE, CAVE)
    if hook != PATCH_SITE_BRANCH:
        raise ValueError("unexpected branch encoding")
    struct.pack_into("<I", main, site_off, hook)
    main[cave_off:cave_off + len(PATCH_BYTES)] = PATCH_BYTES

    # Verify hook, internal branches, and unchanged original image everywhere
    # except the one hook word and the code-cave payload.
    if branch_target(PATCH_SITE, struct.unpack_from("<I", main, site_off)[0]) != CAVE:
        raise ValueError("hook branch verification failed")
    for offset, target in [(24, 0x20144E10), (68, 0x20144E64), (76, 0x20144E48)]:
        word, = struct.unpack_from("<I", main, cave_off + offset)
        if branch_target(CAVE + offset, word) != target:
            raise ValueError(f"internal branch verification failed at cave +0x{offset:X}")
    return bytes(main), {
        "source_main_sha256": SOURCE_SHA256,
        "patched_main_sha256": hashlib.sha256(main).hexdigest(),
        "hook_address": f"0x{PATCH_SITE:08X}",
        "hook_word": f"0x{hook:08X}",
        "code_cave": f"0x{CAVE:08X}",
        "patch_bytes": len(PATCH_BYTES),
        "utf8_cyrillic_self_test_characters": self_test(),
        "scope": "Experimental main-image patch only. Not a DAT and not runtime-validated on IC-705."
    }

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dat", type=Path, help="original European 705E141.dat")
    parser.add_argument("output", type=Path, help="new path for patched ARM main image")
    args = parser.parse_args()
    try:
        if args.output.exists():
            raise ValueError("output already exists; refusing to overwrite")
        patched, report = patch(args.dat.read_bytes())
        args.output.write_bytes(patched)
    except (OSError, ValueError, struct.error) as error:
        parser.error(str(error))
    print(json.dumps(report, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
