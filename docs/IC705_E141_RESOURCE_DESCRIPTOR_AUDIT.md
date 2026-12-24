# E141 resource descriptor audit — 2026-12-24

## Scope and input

Read-only extraction from the verified European IC-705 E141 ARM main image:

- Main image SHA-256: `c6dcce4721b373bce1554abdc6a00d74726b4214f7d20e2e146577504b2692a9`
- Shared font descriptor: `0x20353994`
- Candidate records: 433
- Unique ordered text pairs: 347

The extraction is a structural scan for records containing two string pointers with the same font descriptor. It is **not** proof that the two pointers are language alternatives.

## Encoding counts

Across all 433 candidate records:

| Field | ASCII | Shift-JIS |
|---|---:|---:|
| First string pointer | 359 | 74 |
| Second string pointer | 92 | 341 |

Among the 347 unique ordered pairs, the encoding combinations are:

| First / second | Unique pairs |
|---|---:|
| ASCII / Shift-JIS | 261 |
| Shift-JIS / ASCII | 62 |
| ASCII / ASCII | 19 |
| Shift-JIS / Shift-JIS | 5 |

## Why the candidate set cannot be patched as EN/JA pairs

Several records clearly have different UI roles rather than equivalent translations:

- `いいえ` / `Delete all files?` — negative-action button label and confirmation question.
- `閉じる` / `A Network error occurred.` — close button and message body.
- `CANCEL` / `お待ちください...` — button caption and wait/progress text.
- `パスキー：#` / `キャンセル` — prompt and action label.

Other pairs are plausible translations, for example `Beep Level` / `ビープレベル`, `Display Language` / `表示言語`, and `System Language` / `システム言語`. These examples do not establish that all records with the same pointer offsets are language variants.

## Safe conclusion

1. Keep the 433 records as **candidate two-string descriptors**, not a translation table.
2. Do not repoint the second pointer wholesale to Russian strings.
3. Classify each descriptor by its caller/handler and UI role before editing it.
4. Only the known language selector resources currently have proven EN/JA semantics. The three selector records are handled separately by the existing selector prototype.
5. The UTF-8 decoder hook remains experimental; static self-tests are not runtime proof.

## Next engineering gate

Trace the descriptor consumer/caller for each candidate class. Build a role-aware catalog (label, button, message, prompt, status, value, etc.), then translate only records whose language semantics are established. Preserve action labels, placeholders such as `#`, punctuation, and format tokens. Do not generate an installable DAT until the string format and runtime rendering path are validated.
