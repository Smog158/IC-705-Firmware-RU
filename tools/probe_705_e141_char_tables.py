"""Inspect candidate E141 character-conversion tables without modifying firmware."""

import argparse
import json
from pathlib import Path
import struct

from tools.decode_705_main import decode_main

MAIN_BASE = 0x20005000
EXPECTED_MAIN_SHA256 = "c6dcce4721b373bce1554abdc6a00d74726b4214f7d20e2e146577504b2692a9"
TABLE_POINTERS = 0x20142138
TABLE_COUNT = 18
TABLE_WORDS = 716
CYRILLIC_START = 0x0400
CYRILLIC_END = 0x0530


def inspect(main):
    from hashlib import sha256
    digest = sha256(main).hexdigest()
    if digest != EXPECTED_MAIN_SHA256:
        raise ValueError(f"unverified E141 main image SHA-256: {digest}")

    def offset(address, size):
        start = address - MAIN_BASE
        if start < 0 or start + size > len(main):
            raise ValueError(f"address range outside E141 main image: 0x{address:08X}+0x{size:X}")
        return start

    pointer_offset = offset(TABLE_POINTERS, TABLE_COUNT * 4)
    pointers = struct.unpack_from("<18I", main, pointer_offset)
    tables = []
    for index, pointer in enumerate(pointers):
        table_offset = offset(pointer, TABLE_WORDS * 2)
        values = struct.unpack_from("<716H", main, table_offset)
        mapped = sorted({value for value in values if CYRILLIC_START <= value < CYRILLIC_END})
        basic = all(codepoint in mapped for codepoint in range(0x0400, 0x0460))
        tables.append({
            "index": index,
            "pointer": f"0x{pointer:08X}",
            "entries": len(values),
            "nonzero_entries": sum(value != 0 for value in values),
            "unique_cyrillic_codepoints": len(mapped),
            "basic_cyrillic_complete": basic,
            "extended_cyrillic_complete": all(codepoint in mapped for codepoint in range(0x0460, 0x0530)),
            "cyrillic_codepoints": [f"U+{value:04X}" for value in mapped],
        })
    return {
        "main_sha256": digest,
        "table_pointer_array": f"0x{TABLE_POINTERS:08X}",
        "table_count": TABLE_COUNT,
        "entries_per_table": TABLE_WORDS,
        "tables": tables,
        "interpretation": (
            "These are candidate Unicode conversion tables referenced by E141 code. "
            "Their selector semantics and connection to the normal menu-string path "
            "must be established separately."
        ),
    }


def main_cli():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dat", type=Path)
    args = parser.parse_args()
    try:
        _boot, main, manifest = decode_main(args.dat.read_bytes())
        if manifest["main"]["sha256"] != EXPECTED_MAIN_SHA256:
            raise ValueError("decoded main image does not match the verified E141 hash")
        print(json.dumps(inspect(main), ensure_ascii=False, indent=2))
    except (OSError, ValueError, struct.error) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main_cli()
