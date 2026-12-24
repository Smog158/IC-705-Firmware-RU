"""Verify the E141 byte-string decoder and language-resource pointers (read-only).

This is a static SHA-guarded probe. It does not emulate the decoder or prove
that a Russian resource can be selected at runtime.
"""
import argparse
import json
import struct
from pathlib import Path

from tools.decode_705_main import decode_main

BASE = 0x20005000
MAIN_SHA256 = "c6dcce4721b373bce1554abdc6a00d74726b4214f7d20e2e146577504b2692a9"

def u32(data, address):
    off = address - BASE
    if off < 0 or off + 4 > len(data):
        raise ValueError(f"address outside E141 main image: 0x{address:08X}")
    return struct.unpack_from("<I", data, off)[0]

def check_word(data, address, expected):
    got = u32(data, address)
    if got != expected:
        raise ValueError(f"unexpected word at 0x{address:08X}: 0x{got:08X}, expected 0x{expected:08X}")

def branch_target(address, word):
    imm = word & 0xFFFFFF
    if imm & 0x800000:
        imm -= 1 << 24
    return (address + 8 + (imm << 2)) & 0xFFFFFFFF

def inspect(dat):
    _boot, main, manifest = decode_main(dat)
    if manifest["main"]["sha256"] != MAIN_SHA256:
        raise ValueError("not the verified European E141 ARM image")

    # The converter's third argument is passed through from wrapper r2.
    check_word(main, 0x201419E0, 0xE3520FB3)  # cmp r2, #0xB3
    guard = u32(main, 0x201419E4)
    if branch_target(0x201419E4, guard) != 0x20141C44 or guard >> 28 != 2:
        raise ValueError("converter r2 upper-bound branch changed")

    # 0x20146908 calls the byte-string decoder 0x20144DC8.
    check_word(main, 0x20146908, 0xE92D41F0)
    decoder_call = u32(main, 0x2014695C)
    if branch_target(0x2014695C, decoder_call) != 0x20144DC8:
        raise ValueError("glyph preparation no longer calls the expected string decoder")

    # Decoder prologue and runtime/static lookup-table literals.
    for address, expected in [
        (0x20144DC8, 0xE92D4FF8),
        (0x20144DCC, 0xE1A06000),
        (0x20144DD0, 0xE1A07001),
        (0x20144DD4, 0xE1A09002),
        (0x20144DE8, 0xE30FBF66),
        (0x20144E1C, 0xE08A0183),  # table + record_index * 8
        (0x20144E20, 0xE5900004),  # mapped 32-bit codepoint at record + 4
        (0x20144E3C, 0xE1D110B0),  # key halfword at record + 0
        (0x20144EF0, 0xE1C100B0),  # output UTF-16 code unit
    ]:
        check_word(main, address, expected)

    check_word(main, 0x20145014, 0x20380CE4)
    check_word(main, 0x20145018, 0x203171D4)
    kana_first, kana_second = struct.unpack_from("<II", main, 0x203171D4 - BASE)
    if (kana_first, kana_second) != (0x000030F2, 0x000030A1):
        raise ValueError("unexpected static kana mapping table contents")

    # Paired EN/JA label pointers in E141 static resource descriptors.
    pairs = [
        {
            "label": "Display Language",
            "descriptor_fields": ["0x202F1138", "0x202F1144"],
            "english_address": 0x2035BF08,
            "japanese_address": 0x2035D1C0,
            "english_bytes": b"Display Language\\0",
            "japanese_bytes": bytes.fromhex("95 5c 8e a6 8c be 8c ea 00"),
        },
        {
            "label": "System Language",
            "descriptor_fields": ["0x202F1174", "0x202F1180"],
            "english_address": 0x2035BEF8,
            "japanese_address": 0x2035D1B0,
            "english_bytes": b"System Language\\0",
            "japanese_bytes": bytes.fromhex("83 56 83 58 83 65 83 80 8c be 8c ea 00"),
        },
    ]
    for item in pairs:
        for field, target in zip(item["descriptor_fields"],
                                 [item["english_address"], item["japanese_address"]]):
            check_word(main, int(field, 16), target)
        for key, address in [("english_bytes", item["english_address"]),
                             ("japanese_bytes", item["japanese_address"])]:
            raw = item[key]
            off = address - BASE
            if main[off:off + len(raw)] != raw:
                raise ValueError(f"resource bytes mismatch for {item['label']} {key}")

    # The same option-list pointer is shared by SPEECH Language,
    # Display Language and System Language in the original E141.
    option_array_address = 0x202ED838
    option_pointers = struct.unpack_from("<4I", main, option_array_address - BASE)
    expected_options = (0x20358B9C, 0x20358B90, 0x20358BA4, 0x20358BAC)
    if option_pointers != expected_options:
        raise ValueError("unexpected E141 language option pointer array")
    for address, raw in [
        (0x20358B9C, b"English\\0"),
        (0x20358B90, b"Japanese\\0"),
        (0x20358BA4, bytes.fromhex("89 70 8c ea 00")),
        (0x20358BAC, bytes.fromhex("93 fa 96 7b 8c ea 00")),
    ]:
        off = address - BASE
        if main[off:off + len(raw)] != raw:
            raise ValueError(f"language option string mismatch at 0x{address:08X}")
    option_users = {
        "SPEECH Language": (0x202EF964, 0x202EF95C, 0x2035D1A0),
        "Display Language": (0x202F114C, 0x202F1144, 0x2035D1C0),
        "System Language": (0x202F1188, 0x202F1180, 0x2035D1B0),
    }
    for _label, (list_field, text_field, text_address) in option_users.items():
        check_word(main, list_field, option_array_address)
        check_word(main, text_field, text_address)

    return {
        "base": "European IC-705 E141",
        "main_sha256": MAIN_SHA256,
        "converter": {
            "address": "0x201419D4",
            "third_argument": "r2",
            "guard": "r2 < 0xB3",
            "consequence": "table slots 600..665 are not directly reachable as r2 through this converter path",
        },
        "text_path": {
            "glyph_preparation": "0x20146908",
            "byte_string_decoder": "0x20144DC8",
            "decoder_output": "UTF-16 code units in a caller-provided output array",
            "double_byte_runtime_map": {
                "address": "0x20380CE4",
                "observed_record_count": 256,
                "record_stride_bytes": 8,
                "key_offset": 0,
                "mapped_value_offset": 4,
                "note": "RAM table; its initialization/source is not yet traced",
            },
            "static_kana_map": {
                "address": "0x203171D4",
                "first_codepoints": ["U+30F2", "U+30A1"],
            },
        },
        "language_resource_pairs": [
            {
                "label": p["label"],
                "english_pointer_field": p["descriptor_fields"][0],
                "japanese_pointer_field": p["descriptor_fields"][1],
                "english_string_address": f"0x{p['english_address']:08X}",
                "japanese_string_address": f"0x{p['japanese_address']:08X}",
                "japanese_encoding": "Shift-JIS bytes",
            } for p in pairs
        ],
        "language_option_list": {
            "address": f"0x{option_array_address:08X}",
            "entries": [
                {"address": f"0x{option_pointers[0]:08X}", "text": "English"},
                {"address": f"0x{option_pointers[1]:08X}", "text": "Japanese"},
                {"address": f"0x{option_pointers[2]:08X}", "text": "英語"},
                {"address": f"0x{option_pointers[3]:08X}", "text": "日本語"},
            ],
            "shared_by": list(option_users),
        },
        "scope": (
            "Static instruction and resource-pointer verification only. The normal "
            "string path decodes byte strings to UTF-16 code units before glyph work. "
            "The RAM double-byte map initialization and the runtime selection of EN/JA "
            "resource pointers remain unresolved. No firmware bytes are modified."
        ),
    }

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dat", type=Path, help="original European 705E141.dat")
    args = parser.parse_args()
    try:
        result = inspect(args.dat.read_bytes())
    except (OSError, ValueError, struct.error) as error:
        parser.error(str(error))
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
