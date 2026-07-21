> **Raw lab notes.** Written during development of [bazkhan](https://github.com/pasmod/bazkhan)
> on its demo book (راهنمای تاریخ شاهنشاهی ایران, 1967). Kept as-is for the record —
> see research/FINDINGS.md for the polished synthesis. File paths refer to the private
> research workspace and may not exist in this repo.

# Persian HF OCR Trial — June 2026

Goal: test Persian/Perso-Arabic Hugging Face OCR candidates on this book's real scans, not benchmark claims.
Runner: `scripts/hf_ocr_trial.py` with the project Python environment.

## Pages/Crops

| id | Purpose | Expected key text |
|---|---|---|
| `0001r` | stylized dedication full page | `بمناسبت تاجگذاری فرخنده / شاهنشاه آریامهر و شهبانوی ایران` |
| `0001r_title` | cropped stylized dedication block | same as above |
| `0016r` | ordinary body page | includes `۶۰۰ متر` and `۵۶۷۱ متر` |
| `0016r_damavand_line` | clean single-line body crop | `... قله دماوند ... ۵۶۷۱ متر ...` |

## Results

| Model | Full page | Stylized crop | Clean body line | Verdict |
|---|---|---|---|---|
| `mohajesmaeili/Qwen3-VL-2B-Persian-Arabic-Ocr-v1.0` | Degenerate repetition (`ش!!!!`, `و!!!!`) | Degenerate repetition | Reads words but drops digit: `۵۶۷۱`→`۶۷۱` | Not adoptable; possible non-numeric line sidecar only if heavily gated |
| `oddadmix/Khanandeh-0.1-Persian-OCR-2B-Instruct` | `0001r` empty; `0016r` timed out after >4 min | Garbled (`بنا‌ساخت تاک‌دراک‌ی...`) | Good words, bad digit: `۵۶۷۱`→`۲۷۱` | Not adoptable |
| `NAMAA-Space/Qari-OCR-0.2.2.1-VL-2B-Instruct` | Empty on `0001r` | Arabicized/diacritized, wrong words | Arabic forms/digits; `۵۶۷۱`→`٢٧٧` | Not adoptable for Persian |

## Conclusion

These small Persian/Perso-Arabic specialists do **not** replace `qwen3-vl:32b-instruct` for degraded older Farsi
book pages. They are not full-page layout OCR models, and their line-crop behavior is unsafe around digits. For
this project, keep the current anchor plus `zoom`/`correct`/`gate`/`digitgate`. If revisited, route them only as
optional non-numeric word candidates in the low-confidence selector, never as default text.
