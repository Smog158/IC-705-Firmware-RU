"""Extract candidate two-string descriptors from original E141 (read-only).

The two pointers are not assumed to be language alternatives. See
IC705_E141_RESOURCE_DESCRIPTOR_AUDIT.md before interpreting or patching them.
"""
import argparse
import json
import struct
from pathlib import Path

from tools.decode_705_main import decode_main

BASE = 0x20005000
MAIN_SHA256 = "c6dcce4721b373bce1554abdc6a00d74726b4214f7d20e2e146577504b2692a9"
FONT_DESCRIPTOR = 0x20353994
STRING_START = 0x20350000

def read_string(main, address):
    offset = address - BASE
    if offset < 0 or offset >= len(main):
        raise ValueError(f"string pointer outside E141 main image: 0x{address:08X}")
    stop = min(len(main), offset + 512)
    raw = bytes(main[offset:stop]).split(b"\0", 1)[0]
    if not raw:
        raise ValueError(f"empty string at 0x{address:08X}")
    try:
        return raw.decode("ascii"), "ASCII", raw.hex()
    except UnicodeDecodeError:
        try:
            return raw.decode("shift_jis"), "Shift-JIS", raw.hex()
        except UnicodeDecodeError as error:
            raise ValueError(f"unrecognized text encoding at 0x{address:08X}") from error

def inspect(dat):
    _boot, main, manifest = decode_main(dat)
    if manifest["main"]["sha256"] != MAIN_SHA256:
        raise ValueError("not the verified original European E141 ARM image")

    rows = []
    for off in range(0, len(main) - 0x40, 4):
        words = struct.unpack_from("<16I", main, off)
        text_a_address, text_b_address = words[6], words[9]
        if (words[7] != FONT_DESCRIPTOR or words[10] != FONT_DESCRIPTOR
                or not STRING_START <= text_a_address < BASE + len(main)
                or not STRING_START <= text_b_address < BASE + len(main)):
            continue
        try:
            text_a, enc_a, raw_a = read_string(main, text_a_address)
            text_b, enc_b, raw_b = read_string(main, text_b_address)
        except ValueError:
            continue
        rows.append({
            "descriptor_address": f"0x{BASE + off:08X}",
            "class_or_handler": f"0x{words[2]:08X}",
            "text_a_address": f"0x{text_a_address:08X}",
            "text_a_encoding": enc_a,
            "text_a": text_a,
            "text_a_raw_hex": raw_a,
            "text_b_address": f"0x{text_b_address:08X}",
            "text_b_encoding": enc_b,
            "text_b": text_b,
            "text_b_raw_hex": raw_b,
            "font_descriptor": f"0x{FONT_DESCRIPTOR:08X}",
            "callback": f"0x{words[11]:08X}",
        })

    if not rows:
        raise ValueError("no candidate text descriptors found")
    known = {
        ("Display Language", "表示言語"),
        ("System Language", "システム言語"),
    }
    found = {(row["text_a"], row["text_b"]) for row in rows}
    if not known <= found:
        raise ValueError("known EN/JA resource pairs were not found; descriptor layout changed")
    unique_pairs = {(row["text_a"], row["text_b"]) for row in rows}
    return {
        "base": "European IC-705 E141",
        "main_sha256": MAIN_SHA256,
        "descriptor_count": len(rows),
        "unique_text_pairs": len(unique_pairs),
        "note": (
            "Candidate two-variant descriptors, not all guaranteed EN/JA. "
            "Some text_a entries are themselves Shift-JIS Japanese. Review "
            "encoding and context before translating or repointing resources."
        ),
        "descriptors": rows,
    }

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dat", type=Path, help="original European 705E141.dat")
    parser.add_argument("--output", type=Path, help="optional new JSON output path")
    args = parser.parse_args()
    try:
        result = inspect(args.dat.read_bytes())
        rendered = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
        if args.output:
            if args.output.exists():
                raise ValueError("output already exists; refusing to overwrite")
            args.output.write_text(rendered, encoding="utf-8")
        print(rendered, end="")
    except (OSError, ValueError, struct.error) as error:
        parser.error(str(error))

if __name__ == "__main__":
    main()
