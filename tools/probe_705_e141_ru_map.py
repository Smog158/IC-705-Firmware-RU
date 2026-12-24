"""Verify the E141 main lookup table's Cyrillic-to-glyph mapping (read-only).

This proves the converter can return the built-in TTF glyph IDs for Russian
letters when called with the corresponding internal character indexes. It does
not prove that every firmware text source can emit those indexes.
"""
import argparse
import json
import struct
from pathlib import Path

from tools.decode_705_main import decode_main
from tools.probe_705_cyrillic_fonts import glyph4, probe

BASE = 0x20005000
MAIN_SHA256 = "c6dcce4721b373bce1554abdc6a00d74726b4214f7d20e2e146577504b2692a9"
TABLE_ADDRESS = 0x2031B6B8
TABLE_FIRST_INDEX = 160
FIRST_RUSSIAN_INDEX = 600
RUSSIAN = "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯабвгдеёжзийклмнопрстуфхцчшщъыьэюя"


def inspect(dat):
    _boot, main, manifest = decode_main(dat)
    if manifest["main"]["sha256"] != MAIN_SHA256:
        raise ValueError("not the verified European E141 ARM image")

    # The converter's selector-family 0, index >=160 path loads this literal
    # table for all three selector variants (0, 1, 2).
    literal_offset = 0x2014215C - BASE
    table_pointer, = struct.unpack_from("<I", main, literal_offset)
    if table_pointer != TABLE_ADDRESS:
        raise ValueError(f"unexpected E141 lookup pointer: 0x{table_pointer:08X}")

    _font_report, fonts = probe(dat, RUSSIAN)
    font = fonts[0]
    # Parse the same checked Unicode cmap format-4 table as the font probe.
    num_tables, = struct.unpack_from(">H", font, 4)
    cmap_offset = None
    for i in range(num_tables):
        tag, _checksum, offset, _size = struct.unpack_from(">4sIII", font, 12 + 16 * i)
        if tag == b"cmap":
            cmap_offset = offset
            break
    if cmap_offset is None:
        raise ValueError("main TTF has no cmap")
    cmap_length = struct.unpack_from(">I", font, 12 + 16 * next(
        i for i in range(num_tables)
        if struct.unpack_from(">4s", font, 12 + 16 * i)[0] == b"cmap"
    ) + 12)[0]
    cmap = font[cmap_offset:cmap_offset + cmap_length]
    cmap_table_count, = struct.unpack_from(">H", cmap, 2)
    subtable = None
    for i in range(cmap_table_count):
        platform, encoding, offset = struct.unpack_from(">HHI", cmap, 4 + 8 * i)
        if (platform, encoding) in {(0, 3), (3, 1)} and struct.unpack_from(">H", cmap, offset)[0] == 4:
            subtable = cmap[offset:offset + struct.unpack_from(">H", cmap, offset + 2)[0]]
            break
    if subtable is None:
        raise ValueError("main TTF has no BMP Unicode cmap format 4")

    table_offset = TABLE_ADDRESS - BASE
    values = struct.unpack_from("<716H", main, table_offset)
    rows = []
    for pos, char in enumerate(RUSSIAN):
        internal_index = FIRST_RUSSIAN_INDEX + pos
        glyph_id = values[internal_index - TABLE_FIRST_INDEX]
        expected = glyph4(subtable, ord(char))
        if glyph_id != expected or glyph_id == 0:
            raise ValueError(
                f"mapping mismatch for {char!r} U+{ord(char):04X}: "
                f"lookup={glyph_id}, cmap={expected}"
            )
        rows.append({
            "index": internal_index,
            "character": char,
            "unicode": f"U+{ord(char):04X}",
            "glyph_id": glyph_id,
        })
    return {
        "base": "European IC-705 E141",
        "main_sha256": MAIN_SHA256,
        "lookup_table_address": f"0x{TABLE_ADDRESS:08X}",
        "selector_family": 0,
        "selector_variants": [0, 1, 2],
        "internal_index_range": [FIRST_RUSSIAN_INDEX, FIRST_RUSSIAN_INDEX + len(RUSSIAN) - 1],
        "verified_characters": len(rows),
        "mapping": rows,
        "scope": (
            "Static lookup proof only: the E141 converter table returns the exact "
            "built-in TTF glyph IDs for all 66 Russian letters, including Ё/ё. "
            "This does not yet prove that menu/resource strings or the text-input "
            "path can generate these internal indexes."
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
