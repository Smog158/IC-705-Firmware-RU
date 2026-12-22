"""Render a clearly-labelled 480x272 Russian IC-705 layout study using the E141 font.

This is a visual localization preview, not a firmware emulator or a flashable image.
The font must be extracted from the verified European E141 DAT with
tools.probe_705_cyrillic_fonts.py.
"""

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT = 480, 272
BACKGROUND = (20, 22, 23)
PANEL = (31, 34, 35)
GRID = (65, 69, 68)
WHITE = (235, 236, 229)
MUTED = (155, 161, 155)
YELLOW = (244, 202, 48)
BLACK = (18, 19, 17)

CYRILLIC = (
    "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ"
    "абвгдеёжзийклмнопрстуфхцчшщъыьэюя"
)

MENU = [
    ("Частота", "14.250.000"),
    ("Режим", "USB"),
    ("Фильтр", "FIL1"),
    ("Шумоподавитель", "ВЫКЛ"),
    ("Мощность", "10 Вт"),
    ("Язык интерфейса", "Русский"),
]


def require_cyrillic(font, chars=CYRILLIC):
    missing = [ch for ch in chars if font.getmask(ch).getbbox() is None]
    if missing:
        raise ValueError("font lacks visible Cyrillic glyphs: " + "".join(sorted(set(missing))))


def render(font_path: Path, output: Path):
    regular = ImageFont.truetype(str(font_path), 14)
    small = ImageFont.truetype(str(font_path), 10)
    large = ImageFont.truetype(str(font_path), 24)
    require_cyrillic(regular)

    image = Image.new("RGB", (WIDTH, HEIGHT), BACKGROUND)
    draw = ImageDraw.Draw(image)

    # Status strip and frequency area.
    draw.rectangle((0, 0, WIDTH, 22), fill=PANEL)
    draw.text((10, 4), "IC-705  |  VFO A", font=small, fill=WHITE)
    draw.text((377, 4), "14.250 MHz", font=small, fill=YELLOW)
    draw.text((14, 30), "14.250.000", font=large, fill=WHITE)
    draw.text((365, 39), "USB", font=regular, fill=YELLOW)
    draw.line((10, 65, 470, 65), fill=GRID, width=1)

    # Spectrum / waterfall placeholder: intentionally labelled as a layout study.
    draw.rectangle((10, 73, 470, 146), fill=(12, 14, 15), outline=GRID)
    for x in range(18, 465, 18):
        draw.line((x, 74, x, 145), fill=(31, 37, 37), width=1)
    for y in (92, 111, 130):
        draw.line((11, y, 469, y), fill=(31, 37, 37), width=1)
    points = [(12, 127), (40, 125), (68, 122), (96, 123), (124, 114),
              (152, 100), (180, 118), (208, 126), (236, 122), (264, 116),
              (292, 120), (320, 126), (348, 123), (376, 117), (404, 121),
              (432, 126), (469, 124)]
    draw.line(points, fill=YELLOW, width=2)
    draw.text((16, 77), "СПЕКТР — МАКЕТ", font=small, fill=MUTED)

    # Compact menu panel. Highlighted row shows selection contrast.
    draw.rectangle((10, 154, 470, 257), fill=PANEL, outline=GRID)
    row_h = 17
    for i, (label, value) in enumerate(MENU):
        y = 157 + i * row_h
        if i == 5:
            draw.rectangle((13, y - 1, 467, y + row_h - 1), fill=YELLOW)
            fg, value_fg = BLACK, BLACK
        else:
            fg, value_fg = WHITE, YELLOW
        draw.text((20, y), label, font=small, fill=fg)
        value_w = draw.textbbox((0, 0), value, font=small)[2]
        draw.text((455 - value_w, y), value, font=small, fill=value_fg)

    draw.rectangle((0, 262, WIDTH, HEIGHT), fill=(12, 14, 15))
    draw.text((10, 265), "ЭСКИЗ ЛОКАЛИЗАЦИИ • НЕ ЭКРАН ЭМУЛЯТОРА", font=small, fill=MUTED)

    output.parent.mkdir(parents=True, exist_ok=True)
    image.save(output)
    return {"output": str(output), "size": [WIDTH, HEIGHT], "font": str(font_path),
            "cyrillic_glyphs_checked": len(CYRILLIC), "preview_only": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("font", type=Path, help="E141 font-0.ttf extracted from the original DAT")
    parser.add_argument("output", type=Path, help="PNG destination")
    args = parser.parse_args()
    if not args.font.is_file():
        parser.error(f"font not found: {args.font}")
    try:
        result = render(args.font, args.output)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    import json
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
