"""Build an experimental E141 ARM main image with a Russian language selector.

This applies the UTF-8 decoder hook, creates separate Display/System and SPEECH
option lists, and repoints only those three descriptors. Output is a main-image
binary, NOT an installable DAT. The rest of the Japanese menu resources remain
unchanged, so this is a selector proof-of-concept only.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path

from tools.patch_705_e141_utf8_decoder import patch as patch_utf8

BASE = 0x20005000
POOL_START = 0x20369B48
POOL_END = 0x20369C2C

def offset(address):
    return address - BASE

def get_u32(main, address):
    return struct.unpack_from("<I", main, offset(address))[0]

def put_u32(main, address, value):
    struct.pack_into("<I", main, offset(address), value)

def check_zero_pool(main):
    if any(main[offset(POOL_START):offset(POOL_END)]):
        raise ValueError("candidate Russian string pool is not zero-filled")
    start, end = POOL_START, POOL_END
    for off in range(len(main) - 3):
        value, = struct.unpack_from("<I", main, off)
        if start <= value < end:
            raise ValueError(f"absolute pointer into Russian pool at 0x{BASE + off:08X}")
    for off in range(0, len(main) - 3, 4):
        word, = struct.unpack_from("<I", main, off)
        address = BASE + off
        if word & 0x0E000000 == 0x0A000000:
            imm = word & 0xFFFFFF
            if imm & 0x800000:
                imm -= 1 << 24
            target = address + 8 + (imm << 2)
            if start <= target < end:
                raise ValueError(f"A32 branch into Russian pool at 0x{address:08X}")
        if word & 0x0C5F0000 == 0x041F0000:
            disp = word & 0xFFF
            target = address + 8 + (disp if word & (1 << 23) else -disp)
            if start <= target < end:
                raise ValueError(f"A32 literal load into Russian pool at 0x{address:08X}")
    for off in range(0, len(main) - 1, 2):
        half, = struct.unpack_from("<H", main, off)
        address = BASE + off
        if half & 0xF800 == 0x4800:
            target = ((address + 4) & ~3) + ((half & 0xFF) << 2)
            if start <= target < end:
                raise ValueError(f"Thumb literal load into Russian pool at 0x{address:08X}")
        if half & 0xF800 == 0xE000:
            imm = half & 0x7FF
            if imm & 0x400:
                imm -= 0x800
            target = address + 4 + (imm << 1)
            if start <= target < end:
                raise ValueError(f"Thumb branch into Russian pool at 0x{address:08X}")
        if half & 0xF000 == 0xD000 and ((half >> 8) & 0xF) < 0xE:
            imm = half & 0xFF
            if imm & 0x80:
                imm -= 0x100
            target = address + 4 + (imm << 1)
            if start <= target < end:
                raise ValueError(f"Thumb conditional branch into Russian pool at 0x{address:08X}")

def put_text(main, address, value, limit):
    raw = value.encode("utf-8") + b"\0"
    if len(raw) > limit:
        raise ValueError(f"UTF-8 string too long for reserved slot at 0x{address:08X}")
    main[offset(address):offset(address) + len(raw)] = raw
    return {"address": f"0x{address:08X}", "text": value, "bytes": len(raw)}

def build(dat):
    main, utf8_report = patch_utf8(dat)
    main = bytearray(main)
    check_zero_pool(main)

    # Guard all original descriptors, option pointers and source strings.
    expected_words = {
        0x202F1144: 0x2035D1C0,  # Display Language: Japanese text pointer
        0x202F114C: 0x202ED838,  # Display Language: option list
        0x202F1180: 0x2035D1B0,  # System Language: Japanese text pointer
        0x202F1188: 0x202ED838,  # System Language: option list
        0x202EF95C: 0x2035D1A0,  # SPEECH Language: Japanese text pointer
        0x202EF964: 0x202ED838,  # SPEECH Language: option list
        0x202ED838: 0x20358B9C,
        0x202ED83C: 0x20358B90,
        0x202ED840: 0x20358BA4,
        0x202ED844: 0x20358BAC,
    }
    for address, expected in expected_words.items():
        if get_u32(main, address) != expected:
            raise ValueError(f"unexpected E141 descriptor word at 0x{address:08X}")

    original_option_refs = []
    for off in range(0, len(main) - 3, 4):
        value, = struct.unpack_from("<I", main, off)
        if value == 0x202ED838:
            original_option_refs.append(BASE + off)
    if sorted(original_option_refs) != [0x202EF964, 0x202F114C, 0x202F1188]:
        raise ValueError("unexpected additional users of the original language option list")

    raw_checks = [
        (0x20358B9C, b"English\0"),
        (0x20358B90, b"Japanese\0"),
        (0x20358BA4, bytes.fromhex("89 70 8c ea 00")),
        (0x20358BAC, bytes.fromhex("93 fa 96 7b 8c ea 00")),
        (0x2035D1C0, bytes.fromhex("95 5c 8e a6 8c be 8c ea 00")),
        (0x2035D1B0, bytes.fromhex("83 56 83 58 83 65 83 80 8c be 8c ea 00")),
        (0x2035D1A0, bytes.fromhex("83 58 83 73 81 5b 83 60 8c be 8c ea 00")),
    ]
    for address, expected in raw_checks:
        if main[offset(address):offset(address) + len(expected)] != expected:
            raise ValueError(f"unexpected source string bytes at 0x{address:08X}")

    # New pointer arrays: EN/RU for UI language, EN/JA for speech language.
    display_options = 0x20369B48
    speech_options = 0x20369B58
    russian_ascii = 0x20369B68
    english_ru_label = 0x20369B70
    russian_label = 0x20369B7C
    japanese_ascii = 0x20369B90
    english_speech_label = 0x20369B70
    japanese_speech_label = 0x20369B9C
    display_label = 0x20369BA8
    system_label = 0x20369BC0
    speech_label = 0x20369BD8

    put_text(main, russian_ascii, "Russian", 8)
    put_text(main, english_ru_label, "Англ.", 12)
    put_text(main, russian_label, "Русский", 16)
    put_text(main, japanese_ascii, "Japanese", 12)
    put_text(main, japanese_speech_label, "Япон.", 12)
    put_text(main, display_label, "Язык дисплея", 32)
    put_text(main, system_label, "Язык системы", 32)
    put_text(main, speech_label, "Язык речи", 24)

    struct.pack_into("<4I", main, offset(display_options),
                     0x20358B9C, russian_ascii, english_ru_label, russian_label)
    struct.pack_into("<4I", main, offset(speech_options),
                     0x20358B9C, japanese_ascii, english_speech_label, japanese_speech_label)

    # Repoint only the three known descriptors. SPEECH keeps English/Japanese
    # option semantics; Display/System receive English/Russian.
    for address, value in [
        (0x202F1144, display_label),
        (0x202F114C, display_options),
        (0x202F1180, system_label),
        (0x202F1188, display_options),
        (0x202EF95C, speech_label),
        (0x202EF964, speech_options),
    ]:
        put_u32(main, address, value)

    # Validate option arrays and all repointed labels.
    expected_arrays = [
        (display_options, [0x20358B9C, russian_ascii, english_ru_label, russian_label]),
        (speech_options, [0x20358B9C, japanese_ascii, english_speech_label, japanese_speech_label]),
    ]
    for address, expected in expected_arrays:
        got = list(struct.unpack_from("<4I", main, offset(address)))
        if got != expected:
            raise ValueError(f"option array verification failed at 0x{address:08X}")
    for address, expected in [
        (0x202F1144, display_label), (0x202F1180, system_label),
        (0x202EF95C, speech_label), (0x202F114C, display_options),
        (0x202F1188, display_options), (0x202EF964, speech_options),
    ]:
        if get_u32(main, address) != expected:
            raise ValueError(f"repoint verification failed at 0x{address:08X}")

    report = {
        "source_main_sha256": utf8_report["source_main_sha256"],
        "utf8_patched_main_sha256": utf8_report["patched_main_sha256"],
        "selector_prototype_main_sha256": hashlib.sha256(main).hexdigest(),
        "display_system_options": ["English", "Russian"],
        "speech_options": ["English", "Japanese"],
        "russian_ui_labels": ["Язык дисплея", "Язык системы", "Язык речи"],
        "scope": (
            "Experimental ARM main image only. Russian selector labels/options "
            "are patched, but the remaining Japanese UI resources are not translated. "
            "Not an installable DAT; do not flash."
        ),
    }
    return bytes(main), report

def main_cli():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dat", type=Path, help="original European 705E141.dat")
    parser.add_argument("output", type=Path, help="new path for prototype ARM main image")
    args = parser.parse_args()
    try:
        if args.output.exists():
            raise ValueError("output exists; refusing to overwrite")
        patched, report = build(args.dat.read_bytes())
        args.output.write_bytes(patched)
    except (OSError, ValueError, struct.error) as error:
        parser.error(str(error))
    print(json.dumps(report, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main_cli()
