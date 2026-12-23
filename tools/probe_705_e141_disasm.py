"""Small dependency-free A32 disassembler for verified IC-705 E141 code windows.

This is a read-only inspection aid, not a complete ARM disassembler or emulator.
Unsupported encodings are emitted as .word so no instruction bytes are silently lost.
"""

import argparse
import json
import struct
from hashlib import sha256
from pathlib import Path


BASE = 0x20005000
MAIN_SHA256 = "c6dcce4721b373bce1554abdc6a00d74726b4214f7d20e2e146577504b2692a9"
FUNCTIONS = {
    "selector_initializer": (0x2013A6D4, 0xB0),
    "character_map_converter": (0x201419D4, 0x274),
    "text_conversion_wrapper": (0x20142220, 0x98),
}
CONDS = ("eq", "ne", "cs", "cc", "mi", "pl", "vs", "vc", "hi", "ls", "ge", "lt", "gt", "le", "", "")
REGS = [f"r{i}" for i in range(13)] + ["sp", "lr", "pc"]


def sign_extend(value, bits):
    sign = 1 << (bits - 1)
    return (value ^ sign) - sign


def reg(n):
    return REGS[n & 15]


def decode_a32(word, address):
    """Render a conservative GNU-as-like form for common A32 instructions."""
    suffix = CONDS[(word >> 28) & 15]
    if word & 0x0FFFFFF0 == 0x012FFF10:
        return f"bx{suffix} {reg(word & 15)}"
    if word & 0x0FFFFFF0 == 0x012FFF30:
        return f"blx{suffix} {reg(word & 15)}"

    if word & 0x0E000000 == 0x0A000000:
        target = (address + 8 + (sign_extend(word & 0xFFFFFF, 24) << 2)) & 0xFFFFFFFF
        op = "bl" if word & (1 << 24) else "b"
        return f"{op}{suffix} 0x{target:08X}"

    # Data processing. Multiply encodings are excluded and decoded below.
    if word & 0x0C000000 == 0 and not (word & (1 << 25) == 0 and word & 0x90 == 0x90):
        opcode = (word >> 21) & 15
        names = ("and", "eor", "sub", "rsb", "add", "adc", "sbc", "rsc",
                 "tst", "teq", "cmp", "cmn", "orr", "mov", "bic", "mvn")
        name = names[opcode]
        if word & (1 << 20) and opcode not in (8, 9, 10, 11):
            name += "s"
        name += suffix
        rn, rd = (word >> 16) & 15, (word >> 12) & 15
        if word & (1 << 25):
            imm = word & 255
            rotate = ((word >> 8) & 15) * 2
            value = ((imm >> rotate) | (imm << (32 - rotate) if rotate else 0)) & 0xFFFFFFFF
            operand = f"#0x{value:X}"
        else:
            rm = reg(word & 15)
            shift_type = (word >> 5) & 3
            shift_names = ("lsl", "lsr", "asr", "ror")
            if word & (1 << 4):
                operand = f"{rm}, {shift_names[shift_type]} {reg((word >> 8) & 15)}"
            else:
                amount = (word >> 7) & 31
                operand = rm if amount == 0 and shift_type == 0 else f"{rm}, {shift_names[shift_type]} #{amount or 32}"
        if opcode in (8, 9, 10, 11):
            return f"{name} {reg(rn)}, {operand}"
        if opcode in (13, 15):
            return f"{name} {reg(rd)}, {operand}"
        return f"{name} {reg(rd)}, {reg(rn)}, {operand}"

    if word & 0x0C000000 == 0x04000000 and not (word & (1 << 25)):
        load, byte = bool(word & (1 << 20)), bool(word & (1 << 22))
        pre, up, wb = bool(word & (1 << 24)), bool(word & (1 << 23)), bool(word & (1 << 21))
        rn, rd, offset = (word >> 16) & 15, (word >> 12) & 15, word & 0xFFF
        sign = "" if up else "-"
        base = reg(rn)
        addr = f"[{base}, #{sign}{offset}]" if offset else f"[{base}]"
        if not pre:
            addr = f"[{base}], #{sign}{offset}"
        elif wb:
            addr += "!"
        return f"{'ldr' if load else 'str'}{'b' if byte else ''}{suffix} {reg(rd)}, {addr}"

    if word & 0x0E000000 == 0x08000000:
        load, pre, up = bool(word & (1 << 20)), bool(word & (1 << 24)), bool(word & (1 << 23))
        wb, rn = bool(word & (1 << 21)), (word >> 16) & 15
        mode = ("i" if up else "d") + ("b" if pre else "a")
        regs = [reg(i) for i in range(16) if word & (1 << i)]
        if rn == 13 and wb and not load and mode == "db":
            return f"push{suffix} {{{', '.join(regs)}}}"
        if rn == 13 and wb and load and mode == "ia":
            return f"pop{suffix} {{{', '.join(regs)}}}"
        return f"{'ldm' if load else 'stm'}{mode}{suffix} {reg(rn)}{'!' if wb else ''}, {{{', '.join(regs)}}}"

    if word & 0x0FC000F0 == 0x00000090:
        accumulate = bool(word & (1 << 21))
        rd, rn = (word >> 16) & 15, (word >> 12) & 15
        rs, rm = (word >> 8) & 15, word & 15
        if accumulate:
            return f"mla{suffix} {reg(rd)}, {reg(rm)}, {reg(rs)}, {reg(rn)}"
        return f"mul{suffix} {reg(rd)}, {reg(rm)}, {reg(rs)}"

    return f".word 0x{word:08X}"


def disassemble(main, name, address, size):
    offset = address - BASE
    if offset < 0 or offset + size > len(main) or size % 4:
        raise ValueError(f"invalid aligned code window for {name}: 0x{address:08X}+0x{size:X}")
    rows = []
    for pos in range(offset, offset + size, 4):
        word, = struct.unpack_from("<I", main, pos)
        pc = BASE + pos
        rows.append({"address": f"0x{pc:08X}", "word": f"0x{word:08X}",
                     "instruction": decode_a32(word, pc)})
    return {"name": name, "address": f"0x{address:08X}", "bytes": size, "instructions": rows}


def inspect(main, selected=None):
    digest = sha256(main).hexdigest()
    if digest != MAIN_SHA256:
        raise ValueError(f"not the verified E141 ARM image: {digest}")
    names = list(FUNCTIONS) if not selected else selected
    unknown = sorted(set(names) - set(FUNCTIONS))
    if unknown:
        raise ValueError(f"unknown function name(s): {', '.join(unknown)}")
    return {
        "main_sha256": digest,
        "base_address": f"0x{BASE:08X}",
        "decoder_scope": "A32 common control-flow, data-processing, load/store and block-transfer subset; unsupported encodings remain .word",
        "functions": [disassemble(main, name, *FUNCTIONS[name]) for name in names],
    }


def main_cli():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dat", type=Path, help="original European 705E141.dat")
    parser.add_argument("--function", action="append", choices=sorted(FUNCTIONS),
                        help="limit output; repeatable")
    args = parser.parse_args()
    try:
        from tools.decode_705_main import decode_main
        _boot, main, manifest = decode_main(args.dat.read_bytes())
        if manifest["main"]["sha256"] != MAIN_SHA256:
            raise ValueError("DAT did not decode to the verified E141 main image")
        print(json.dumps(inspect(main, args.function), ensure_ascii=False, indent=2))
    except (OSError, ValueError, struct.error) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main_cli()
