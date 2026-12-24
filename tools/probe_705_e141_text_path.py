"""Trace E141's built-in character-map routine and its direct callers (read-only)."""

import argparse
import json
import struct
from hashlib import sha256
from pathlib import Path

from tools.decode_705_main import decode_main

BASE = 0x20005000
MAIN_SHA256 = "c6dcce4721b373bce1554abdc6a00d74726b4214f7d20e2e146577504b2692a9"
MAP_POINTERS = 0x20142138
MAP_COUNT = 18
MAP_WORDS = 716
CONVERTER = 0x201419D4
TEXT_WRAPPER = 0x20142220
SELECTOR_INIT = 0x2013A6D4
LABELS = {
    "display_english": b"Display Language\0",
    "system_english": b"System Language\0",
    "display_japanese": bytes.fromhex("95 5c 8e a6 8c be 8c ea 00"),
    "system_japanese": bytes.fromhex("83 56 83 58 83 65 83 80 8c be 8c ea 00"),
}


def address_offset(address, size, length):
    offset = address - BASE
    if offset < 0 or offset + size > length:
        raise ValueError(f"address outside E141 main image: 0x{address:08X}")
    return offset


def bl_target(pc, word):
    imm = word & 0xFFFFFF
    if imm & 0x800000:
        imm -= 1 << 24
    return (pc + 8 + (imm << 2)) & 0xFFFFFFFF


def direct_bl_sites(main, target):
    """Return aligned A32 BL candidates; code/data and Thumb calls need separate validation."""
    sites = []
    for off in range(0, len(main) - 3, 4):
        word, = struct.unpack_from("<I", main, off)
        if word & 0x0F000000 == 0x0B000000 and (word >> 28) != 0xF:
            pc = BASE + off
            if bl_target(pc, word) == target:
                sites.append(hex(pc))
    return sites


def inspect(main):
    digest = sha256(main).hexdigest()
    if digest != MAIN_SHA256:
        raise ValueError(f"not the verified E141 ARM image: {digest}")

    ptr_off = address_offset(MAP_POINTERS, MAP_COUNT * 4, len(main))
    pointers = struct.unpack_from("<18I", main, ptr_off)
    tables = []
    for index, pointer in enumerate(pointers):
        table_off = address_offset(pointer, MAP_WORDS * 14, len(main))
        values = struct.unpack_from("<5012H", main, table_off)
        fields = [values[field::7] for field in range(7)]
        cyrillic_counts = [len({v for v in lane if 0x0400 <= v < 0x0530}) for lane in fields]
        tables.append({
            "index": index,
            "address": hex(pointer),
            "record_size_bytes": 14,
            "cyrillic_range_counts_by_field": cyrillic_counts,
            "first_record_fields": [f"0x{v:04X}" for v in values[:7]],
        })

    labels = {}
    for name, raw in LABELS.items():
        off = main.find(raw)
        if off < 0:
            raise ValueError(f"missing expected E141 menu string: {name}")
        labels[name] = {"address": hex(BASE + off), "bytes": raw.hex(" ")}

    converter_off = address_offset(CONVERTER, 0x274, len(main))
    wrapper_off = address_offset(TEXT_WRAPPER, 0x98, len(main))
    init_off = address_offset(SELECTOR_INIT, 0xB0, len(main))
    converter_calls = direct_bl_sites(main, CONVERTER)
    wrapper_calls = direct_bl_sites(main, TEXT_WRAPPER)

    # Guard the specific A32 function shapes that support the observations below.
    if struct.unpack_from("<I", main, converter_off)[0] != 0xE92D40F0:
        raise ValueError("unexpected E141 character-map routine prologue")
    if struct.unpack_from("<I", main, wrapper_off)[0] != 0xE92D40F0:
        raise ValueError("unexpected E141 text-wrapper prologue")
    if struct.unpack_from("<I", main, init_off)[0] != 0xE92D40F8:
        raise ValueError("unexpected E141 selector-initializer prologue")

    # The converter's first block dispatches on two selector bytes and a 716-entry index.
    # These are observed input constraints, not user-facing language names.
    return {
        "main_sha256": digest,
        "addresses": {
            "map_pointer_array": hex(MAP_POINTERS),
            "character_map_converter": hex(CONVERTER),
            "text_conversion_wrapper": hex(TEXT_WRAPPER),
            "selector_initializer": hex(SELECTOR_INIT),
        },
        "map_count": MAP_COUNT,
        "records_per_map": MAP_WORDS,
        "fields_per_record": 7,
        "maps": tables,
        "direct_calls_scope": "Aligned A32 BL candidates only; excludes BLX immediate, Thumb calls and does not distinguish embedded data.",
        "direct_calls": {
            "to_character_map_converter": {"count": len(converter_calls), "sites": converter_calls},
            "to_text_conversion_wrapper": {"count": len(wrapper_calls), "sites": wrapper_calls[:80],
                                           "sites_truncated": len(wrapper_calls) > 80},
        },
        "menu_strings": labels,
        "selector_state": {
            "family_byte_address": "0x20380CE0",
            "map_variant_byte_address": "0x20380CE2",
            "initializer_inputs": ["0x204BAB5C", "0x204BD690"],
            "notes": (
                "The initializer at 0x2013A6D4 stores selector bytes used by the text wrapper. "
                "The converter accepts family values 0/1 and variant values 0/1/2 in its "
                "observed branches. A full E141 boot-state trace is still required to name "
                "these selectors and confirm which mapping is used by each menu page."
            ),
        },
        "conclusion": (
            "E141 contains built-in character-index-to-16-bit-value maps, and the stock "
            "text-conversion path calls the routine that selects among them. This is stronger "
            "than merely finding unused Unicode-looking data, but it does not yet prove that "
            "the Russian map is selected by the normal E141 menu at runtime."
        ),
    }


def main_cli():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dat", type=Path)
    args = parser.parse_args()
    try:
        _boot, main, manifest = decode_main(args.dat.read_bytes())
        if manifest["main"]["sha256"] != MAIN_SHA256:
            raise ValueError("DAT did not decode to the verified E141 main image")
        print(json.dumps(inspect(main), ensure_ascii=False, indent=2))
    except (OSError, ValueError, struct.error) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main_cli()
