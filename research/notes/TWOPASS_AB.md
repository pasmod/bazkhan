> **Raw lab notes.** Written during development of [bazkhan](https://github.com/pasmod/bazkhan)
> on its demo book (راهنمای تاریخ شاهنشاهی ایران, 1967). Kept as-is for the record —
> see research/FINDINGS.md for the polished synthesis. File paths refer to the private
> research workspace and may not exist in this repo.

# Two-pass layout-OCR A/B — result (KEEP single-call)

**Question (next-steps #1 / MODEL_RESEARCH finding 1):** the Qwen3-VL Technical Report says the model is
worse asked for text **and** bbox in one prompt. Does splitting into a **content pass** (transcription only)
+ a **layout pass** (bbox only) improve *text accuracy* on degraded Persian?

**Setup.** `scripts/layout_ocr_2pass.py`: reuse the existing single-call `eval/layout/<id>.json` as the
geometry+baseline (pass B), add a dedicated content pass A (`qwen3-vl:32b-instruct`, temp 0, JSON array of
`{type,text}`, no bbox), merge A's text into B's boxes by normalized-text similarity. Output keeps both
`text` (2-pass) and `text_single` (baseline) → `eval/layout_2pass/<id>.json`. Judged by Claude **against the
scan pixels** (not world-knowledge) on the 5 known-garbled pages.

## Verdict: **single-call wins — do NOT adopt blanket two-pass.**

| Page | Winner | Evidence (verified against the scan) |
|---|---|---|
| 016r | **2-pass** | heading `وریاچه`→**`دریاچه`های ایران** ✓ (confirmed in scan), ZWNJ added throughout, Damavand `۵۷۷۱`→`۵۶۷۱` |
| 013l | 2-pass (mild) | `چاپی`→`چاپخانه`, `زاده`→`زادگاه` |
| 018r | murky / tie | real fixes (`کادوسیان`, `در مورد`, sentence completion) BUT block-merge artifacts + a hallucination (`بس زا`→`بسیار`) |
| 019r | **single-call** | 2-pass merged words (`از قبیل`→`ازقبیل`, `نور وعوامل`→`نوروعوامل`), dropped ZWNJ (`آریایی‌ها`→`آریائیها`), `دامنه‌های`→`دادنه‌های` (single-call had it right) |
| 020r | **single-call (decisive)** | content pass turned **`ماد`→`مام` on all 19 occurrences** — the page's central proper noun (title `تشکیل دولت ماد`, confirmed in scan) — and injected **Hebrew characters** (א ו ר). Single-call: `ماد`×18, `مام`×1. |

2 clear 2-pass wins, 2 clear single-call wins (one catastrophic), 1 tie.

## Why keep single-call

- The dedicated **content pass is unstable on the hardest scans**. The 020r failure is **deterministic**
  (temp 0) and **systematic** — a confident, fluent-looking corruption of the page's key proper noun on
  *every* instance, plus stray Hebrew glyphs. That is exactly the **asymmetric "fluent-but-wrong, silently
  corrupts the corpus"** failure the whole project is designed to avoid (cf. `CORRECTOR_REPORT.md`): a
  residual garble is visibly wrong and recoverable; `مام` reads as a plausible word and silently poisons the
  text.
- The win pattern is **inverse to scan quality**: the content pass helps the messy pages it can re-read
  (016r, 013l) but *regresses* the already-clean pages (019r conf 0.889, 020r conf 0.963) by merging words,
  dropping ZWNJ, and over-reading. Single-call is the more robust default.
- The genuine recoveries the content pass makes (e.g. `دریاچه`) are exactly what the **guardrailed corrector
  + pixel-gate** stages already deliver *with* protection. An unguarded second OCR offers no advantage over
  that path and adds a worse failure mode.

**Action taken:** pipeline unchanged — `layout_ocr.py` (single-call) stays the OCR anchor. `layout_ocr_2pass.py`
is kept for reference/repro. Recovery of OCR errors is the job of `correct_layout.py` + `gate_layout.py`
(steps 2–3), which are guardrailed against precisely this hallucination class.
