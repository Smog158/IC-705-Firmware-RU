# IC-705 Russian localization — engineering handoff

**Target:** European IC-705, with a selectable Russian display language and an unchanged English option.

**Current input supplied by the operator:** `705E141.dat` (official European 1.41 firmware).
**Repository patch baseline:** BI1BIF v1.10.0 documents the European/US E140 build and explicitly requires the original Icom 1.40 DAT as converter input. E141 is therefore not interchangeable with E140 and must not be passed to that converter as though it were a supported base.

## Safety and scope

- Do not modify the supplied DAT or produce a flashable image until the E141 layout, checksums, region identity, update path and recovery route have been independently verified.
- Do not flash an experimental localization to the radio.
- Keep the English UI and all existing radio settings, memories, region-specific resources and A/B slot behavior intact.
- A PC preview or emulator result is not proof that the radio can load an added font or language resource at boot.
- Keep upstream BI1BIF code and assets attributed; follow each component's license.

## Evidence already present in this repository

The research notes document a Japanese J140/J132 path from the display-language setting through menu text conversion and the built-in fonts. They also document an offline third-language experiment in the PC emulator. This is useful architectural evidence, but it is **not yet proof for European E140/E141**.

The documented Japanese implementation has two separate settings:
- Display language (CI-V selector 0163).
- System language (CI-V selector 0164).

The Japanese research found that the stock display-language selector and state packing only support two choices. A third value could be stored in the emulator but did not propagate consistently through the original UI. The menu conversion and built-in font also lack many non-Japanese glyphs. The experiment used injected preview resources in PC RAM; it did not establish a supported on-radio resource-loading interface.

## Required E-series investigation

1. Identify and hash the exact E141 input; record file size, DAT structure, region and version markers.
2. Compare E141 against the official European E140 baseline at the validated component/group level. Do not assume J140 offsets or tables apply to E-series firmware.
3. Trace E-series display-language and system-language settings independently, including menu visibility, persistence and CI-V behavior.
4. Trace the E-series text conversion and font-loading paths. Establish whether Russian Cyrillic glyphs already exist and whether a supported resource-loading path exists.
5. Build an E-series-only PC preview first. Verify English ↔ Russian switching, system-language isolation, persistence across a fresh emulator instance, and fallback for missing glyphs.
6. Only after the above gates pass, prepare a minimal reversible test artifact and document the independent recovery procedure.

## Russian terminology — initial draft

These are translation candidates for a preview glossary, not claims about existing firmware string IDs or DAT offsets.

| English label | Russian candidate |
| --- | --- |
| Display Language | Язык интерфейса |
| System Language | Системный язык |
| English | Английский |
| Russian | Русский |
| Frequency | Частота |
| Mode | Режим |
| Power | Мощность |
| Volume | Громкость |
| Squelch | Шумоподавитель |
| Scope | Спектр |
| Memory | Память |
| Save | Сохранить |
| Cancel | Отмена |
| Back | Назад |
| Settings | Настройки |
| Display | Дисплей |
| GPS | GPS |
| SD Card | Карта SD |
| Firmware Update | Обновление прошивки |

Terminology must be checked against the actual E-series menu context and available pixel width. Preserve standard amateur-radio abbreviations, callsigns, frequencies, units, CI-V fields, filenames and received user data unless a separate requirement explicitly says otherwise.

## Acceptance checklist

- [ ] E141 identity and structure independently verified.
- [ ] E140 ↔ E141 component comparison documented.
- [ ] E-series language fields and menu behavior traced.
- [ ] E-series Cyrillic conversion and font coverage measured.
- [ ] A real resource-loading path established (or the project explicitly stops short of claiming on-radio support).
- [ ] Russian preview fits the 480×272 display with no clipping or overlap.
- [ ] English ↔ Russian switching works; system-language behavior is unchanged.
- [ ] Language choice survives emulator restart.
- [ ] Missing-glyph fallback remains readable.
- [ ] All tests pass; no experimental DAT is flashed.

**Status:** investigation and preview preparation only. No flashable Russian E141 firmware is claimed by this document.
