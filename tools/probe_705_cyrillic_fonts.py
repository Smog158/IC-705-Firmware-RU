"""Read-only inspection of embedded Unicode TrueType fonts in an IC-705 DAT."""

import argparse
import json
from pathlib import Path
import struct

from tools.decode_705_main import BOOT_SIZE, checked_group_a, decode_a_range, decode_boot
from tools.firmware_scan import identify

DEFAULT_CHARS = (
    "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ"
    "абвгдеёжзийклмнопрстуфхцчшщъыьэюя"
    "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
)
MARKER = b"SX4075 V1.00-000"


def u16(data, offset):
    return struct.unpack_from(">H", data, offset)[0]


def glyph4(cmap, codepoint):
    if len(cmap) < 16 or u16(cmap, 0) != 4 or u16(cmap, 2) != len(cmap):
        raise ValueError("invalid TrueType cmap format 4")
    twice = u16(cmap, 6)
    if not twice or twice % 2 or 16 + 4 * twice > len(cmap):
        raise ValueError("invalid cmap segment count")
    for i in range(0, twice, 2):
        end = u16(cmap, 14 + i)
        if codepoint > end:
            continue
        start = u16(cmap, 16 + twice + i)
        if codepoint < start:
            return 0
        delta = u16(cmap, 16 + 2 * twice + i)
        pos = 16 + 3 * twice + i
        advance = u16(cmap, pos)
        if not advance:
            return (codepoint + delta) & 0xFFFF
        index = pos + advance + 2 * (codepoint - start)
        if index < 16 + 4 * twice or index + 2 > len(cmap):
            raise ValueError("cmap glyph index exceeds bounds")
        raw = u16(cmap, index)
        return (raw + delta) & 0xFFFF if raw else 0
    return 0


def inspect_font(font, chars):
    if len(font) < 12 or font[:4] != b"\\0\\1\\0\\0":
        raise ValueError("font record is not TrueType")
    count = u16(font, 4)
    directory_end = 12 + count * 16
    if directory_end > len(font):
        raise ValueError("truncated TrueType directory")
    tables = {}
    for tag, _checksum, offset, size in struct.iter_unpack(">4sIII", font[12:directory_end]):
        if tag in tables or offset < directory_end or offset + size > len(font):
            raise ValueError("invalid TrueType table directory")
        tables[tag] = font[offset:offset + size]
    if (len(tables.get(b"head", b"")) < 54 or tables[b"head"][12:16] != b"\\x5f\\x0f\\x3c\\xf5"
            or len(tables.get(b"maxp", b"")) < 6 or len(tables.get(b"cmap", b"")) < 4
            or not {b"glyf", b"loca"} <= tables.keys()):
        raise ValueError("missing or invalid TrueType outline tables")
    checksum = sum(n for (n,) in struct.iter_unpack(">I", font + b"\\0" * (-len(font) % 4))) & 0xFFFFFFFF
    if checksum != 0xB1B0AFBA:
        raise ValueError("invalid TrueType checksum")
    glyph_count = u16(tables[b"maxp"], 4)
    cmap = tables[b"cmap"]
    directory_end = 4 + 8 * u16(cmap, 2)
    if directory_end > len(cmap):
        raise ValueError("truncated cmap directory")
    subtables = {}
    for platform, encoding, offset in struct.iter_unpack(">HHI", cmap[4:directory_end]):
        if (platform, encoding) not in {(0, 3), (3, 1)}:
            continue
        if offset < directory_end or offset + 4 > len(cmap):
            raise ValueError("invalid Unicode cmap offset")
        if u16(cmap, offset) == 4:
            stop = offset + u16(cmap, offset + 2)
            if stop > len(cmap):
                raise ValueError("truncated Unicode cmap")
            subtables[f"{platform}/{encoding}"] = cmap[offset:stop]
    if not subtables:
        raise ValueError("no BMP Unicode format 4 cmap")
    glyphs = {}
    for char in dict.fromkeys(chars):
        ids = {glyph4(sub, ord(char)) for sub in subtables.values()}
        if len(ids) != 1 or max(ids) >= glyph_count:
            raise ValueError(f"invalid/conflicting glyph id for U+{ord(char):04X}")
        glyphs[f"U+{ord(char):04X}"] = {"character": char, "glyph_id": ids.pop()}
    return {"table_count": count, "glyph_count": glyph_count,
            "unicode_cmaps": list(subtables), "glyphs": glyphs}


def probe(data, chars=DEFAULT_CHARS):
    if any(ord(char) > 0xFFFF for char in chars):
        raise ValueError("only BMP characters are supported")
    info, group = checked_group_a(data)
    boot, _ = decode_boot(data, group)
    end = group["end_exclusive"]
    tail_size = struct.unpack_from("<I", data, 0x40)[0]
    if not 0 < tail_size <= end - group["offset"] - BOOT_SIZE:
        raise ValueError("invalid group-A font-tail size")
    tail_offset = end - tail_size
    decoded_start = group["offset"] + BOOT_SIZE
    tail = bytes(decode_a_range(data, decoded_start, end - decoded_start, boot[-1])[-tail_size:])
    if tail[-16:] != MARKER:
        raise ValueError("unexpected IC-705 font-tail marker")
    pos, fonts, entries = 0, [], []
    for index in range(2):
        if pos + 4 > len(tail) - 16:
            raise ValueError("truncated font record header")
        size = struct.unpack_from("<I", tail, pos)[0]
        stop = pos + 4 + size
        if not size or stop > len(tail) - 16:
            raise ValueError("font record exceeds tail bounds")
        font = tail[pos + 4:stop]
        entries.append({"index": index, "header_file_offset": tail_offset + pos,
                        "font_file_offset": tail_offset + pos + 4,
                        **identify(font), **inspect_font(font, chars)})
        fonts.append(font)
        pos = stop
    padding = tail[pos:-16]
    if padding.strip(b"\\xff"):
        raise ValueError("unexpected non-FF data after font records")
    return {"input": info, "group_a": {"offset": group["offset"], "end_exclusive": end},
            "decoded_tail": {"file_offset": tail_offset, **identify(tail),
                             "ff_padding_bytes": len(padding), "marker": MARKER.decode("ascii")},
            "fonts": entries}, fonts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dat", type=Path)
    parser.add_argument("--chars", default=DEFAULT_CHARS)
    parser.add_argument("--extract-to", type=Path, help="optional local-only extraction directory")
    args = parser.parse_args()
    try:
        report, fonts = probe(args.dat.read_bytes(), args.chars)
        if args.extract_to:
            args.extract_to.mkdir(parents=True, exist_ok=False)
            for index, font in enumerate(fonts):
                (args.extract_to / f"font-{index}.ttf").write_bytes(font)
    except (OSError, ValueError, struct.error) as error:
        parser.error(str(error))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
