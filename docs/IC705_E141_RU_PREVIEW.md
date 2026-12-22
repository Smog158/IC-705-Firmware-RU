# E141 Russian screen layout preview

The repository now includes `tools/render_705_ru_preview.py`. It draws a 480×272 PNG layout study using the **actual main TrueType font extracted from the European E141 DAT**. It checks that every Russian uppercase/lowercase letter, including Ё/ё, has a visible glyph before drawing.

This is deliberately a visual preview, not a firmware emulator, not a proof of the E141 runtime text path, and not a flashable image. The spectrum trace and menu values are illustrative layout elements.

## Run locally

Keep the original DAT and extracted Icom font files local; do not commit them.

```powershell
py -3 -m pip install -r requirements-preview.txt
py -3 -m tools.probe_705_cyrillic_fonts firmware/705E141.dat --extract-to .analysis/e141-fonts
py -3 -m tools.render_705_ru_preview .analysis/e141-fonts/font-0.ttf .analysis/e141-ru-preview.png
```

The extraction command creates a new directory and intentionally fails if that directory already exists. Choose another output directory for another run.

## Current boundary

The verified E141 main image is not yet supported by the J140/J132 full-menu emulator profile. The preview therefore validates the actual E141 font and gives a pixel-level Russian layout target, but does not execute E141's menu firmware. The E141 converter's seven 16-bit fields and selector semantics still need runtime tracing. No DAT bytes are patched and no radio is updated.
