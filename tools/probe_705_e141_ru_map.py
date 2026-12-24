"""Verify static Cyrillic glyph-ID values in E141's lookup data (read-only).

The checked entries are table slots 600..665, NOT proven input indexes for the
text converter. The converter's third argument is guarded to values below 0xB3.
This probe deliberately distinguishes static table contents from reachability.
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
FIRST_RUSSIAN_TABLE_SLOT = 600
RUSSIAN = "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯабвгдеёжзийклмнопрстуфхцчшщъыьэюя"


def inspect(dat):
    _boot, main, manifest = decode_main(dat)
    if manifest["main"]["sha256"] != MAIN_SHA256:
        raise ValueError("not the verified European E141 ARM image")

    # This literal points into the E141 lookup data. Do not infer that every
    # slot in the 716-word region is reachable through the converter.
    literal_offset = 0x2014215C - BASE
    table_pointer, = struct.unpack_from("<I", main, literal_offset)
    if table_pointer != TABLE_ADDRESS:
        raise ValueError(f"unexpected E141 lookup pointer: 0x{table_pointer:08X}")

    # Guard the converter's actual third-argument input limit. The wrapper
    # passes its original r2 argument through as converter r2.
    cmp_word, = struct.unpack_from("<I", main, 0x201419E0 - BASE)
    branch_word, = struct.unpack_from("<I", main, 0x201419E4 - BASE)
    imm = branch_word & 0xFFFFFF
    if imm & 0x800000:
        imm -= 1 << 24
    branch_target = (0x201419E4 + 8 + (imm << 2)) & 0xFFFFFFFF
    if cmp_word != 0xE3520FB3 or branch_target != 0x20141C44:
        raise ValueError("unexpected E141 converter input guard; re-audit reachability")
    converter_r2_exclusive_limit = 0xB3

    _font_report, fonts = probe(dat, RUSSIAN)
    font = fonts[0]
    # Parse the same checked Unicode cmap format-4 table as the font probe.
    num_tables, = struct.unpack_from(">H", font, 4)
    cmap_offset = cmap_length = None
    for i in range(num_tables):
        tag, _checksum, offset, size = struct.unpack_from(">4sIII", font, 12 + 16 * i)
        if tag == b"cmap":
            cmap_offset, cmap_length = offset, size
            break
    if cmap_offset is None:
        raise ValueError("main TTF has no cmap")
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
        table_entry_index = FIRST_RUSSIAN_TABLE_SLOT + pos
        glyph_id = values[table_entry_index - TABLE_FIRST_INDEX]
        expected = glyph4(subtable, ord(char))
        if glyph_id != expected or glyph_id == 0:
            raise ValueError(
                f"mapping mismatch for {char!r} U+{ord(char):04X}: "
                f"lookup={glyph_id}, cmap={expected}"
            )
        rows.append({
            "table_entry_index": table_entry_index,
            "character": char,
            "unicode": f"U+{ord(char):04X}",
            "glyph_id": glyph_id,
        })
    return {
        "base": "European IC-705 E141",
        "main_sha256": MAIN_SHA256,
        "lookup_table_address": f"0x{TABLE_ADDRESS:08X}",
        "table_entry_range": [FIRST_RUSSIAN_TABLE_SLOT, FIRST_RUSSIAN_TABLE_SLOT + len(RUSSIAN) - 1],
        "converter_third_argument_r2_exclusive_limit": converter_r2_exclusive_limit,
        "direct_input_reachability": "NOT PROVEN: slots 600..665 exceed the converter's guarded r2 input range 0..178 and must not be described as directly callable glyph indexes.",
        "verified_characters": len(rows),
        "mapping": rows,
        "scope": (
            "Static data proof only: table slots 600..665 contain the exact built-in "
            "TTF Glyph IDs for all 66 Russian letters, including Ё/ё. The converter "
            "rejects a direct third-argument r2 value >= 0xB3, so these slot numbers "
            "are not directly reachable through the currently traced wrapper path. "
            "The normal text decoder is a separate path and must be traced/extended."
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
