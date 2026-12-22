"""Inspect seven-word E141 character-map records without modifying firmware."""

import argparse
import json
import struct
from hashlib import sha256
from pathlib import Path

from tools.decode_705_main import decode_main

BASE = 0x20005000
MAIN_SHA256 = "c6dcce4721b373bce1554abdc6a00d74726b4214f7d20e2e146577504b2692a9"
POINTER_ARRAY = 0x20142138
TABLE_COUNT = 18
CHARACTER_COUNT = 716
FIELDS_PER_CHARACTER = 7


def offset(address, size, length):
    start = address - BASE
    if start < 0 or start + size > length:
        raise ValueError(f"address outside E141 main image: 0x{address:08X}")
    return start


def inspect(main):
    digest = sha256(main).hexdigest()
    if digest != MAIN_SHA256:
        raise ValueError(f"unverified E141 main image SHA-256: {digest}")
    ptr_off = offset(POINTER_ARRAY, TABLE_COUNT * 4, len(main))
    pointers = struct.unpack_from("<18I", main, ptr_off)
    tables = []
    for index, pointer in enumerate(pointers):
        size = CHARACTER_COUNT * FIELDS_PER_CHARACTER * 2
        table_off = offset(pointer, size, len(main))
        values = struct.unpack_from("<5012H", main, table_off)
        fields = []
        for field in range(FIELDS_PER_CHARACTER):
            lane = values[field::FIELDS_PER_CHARACTER]
            cyrillic = sorted({v for v in lane if 0x0400 <= v < 0x0530})
            fields.append({
                "field": field,
                "unique_values": len(set(lane)),
                "cyrillic_values_in_range": len(cyrillic),
                "basic_cyrillic_complete": all(v in cyrillic for v in range(0x0400, 0x0460)),
                "extended_cyrillic_complete": all(v in cyrillic for v in range(0x0460, 0x0530)),
                "first_values": [f"0x{v:04X}" for v in lane[:12]],
            })
        tables.append({
            "index": index,
            "address": f"0x{pointer:08X}",
            "record_count_examined": CHARACTER_COUNT,
            "fields_per_record": FIELDS_PER_CHARACTER,
            "fields": fields,
        })
    return {
        "main_sha256": digest,
        "pointer_array": f"0x{POINTER_ARRAY:08X}",
        "table_count": TABLE_COUNT,
        "record_count_examined": CHARACTER_COUNT,
        "record_size_bytes": FIELDS_PER_CHARACTER * 2,
        "tables": tables,
        "interpretation": (
            "The converter copies seven 16-bit fields (14 bytes) for one indexed record. "
            "These fields are not a flat Unicode codepoint array. Counts by field are "
            "descriptive only; their semantics and the menu-selected map still require "
            "runtime tracing."
        ),
    }


def main_cli():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dat", type=Path)
    args = parser.parse_args()
    try:
        _boot, main, manifest = decode_main(args.dat.read_bytes())
        if manifest["main"]["sha256"] != MAIN_SHA256:
            raise ValueError("DAT did not decode to the verified E141 ARM image")
        print(json.dumps(inspect(main), ensure_ascii=False, indent=2))
    except (OSError, ValueError, struct.error) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main_cli()
