> **Raw lab notes.** Written during development of [bazkhan](https://github.com/pasmod/bazkhan)
> on its demo book (راهنمای تاریخ شاهنشاهی ایران, 1967). Kept as-is for the record —
> see research/FINDINGS.md for the polished synthesis. File paths refer to the private
> research workspace and may not exist in this repo.

# Corrector bake-off (layout-block, task-specific) — KEEP `gemma3:27b`

Re-runs the "which local corrector?" question **at the layout-block level** (the actual pipeline stage),
not the earlier ensemble/glossary spread-level test (`CORRECTOR_REPORT.md`). Same guardrails as
`correct_layout.py` (digit-lock, Latin-guard, Persian-char norm, conservative prompt) applied identically to
all three models via `scripts/bakeoff_corrector.py` → `eval/_bakeoff/<model>/<id>.json`. Judged by Claude
**against the scan pixels** on a 7-page set: 5 garbled (013l, 016r, 018r, 019r, 020r) + dense-TOC/preface
011r + messy-prose 013r. Compare view: `scripts/bakeoff_compare.py`.

## Verdict: **`gemma3:27b`** (confirms the current default).

| Model | Recovery (real fixes) | Hallucination / faithfulness | Output reliability |
|---|---|---|---|
| **gemma3:27b ✅** | **High** | **Low on prose** (one gateable class) | 7/7 well-formed |
| qwen3:32b | **Low** (under-recovers) | Low but non-zero | 7/7 well-formed |
| llama3.3:70b | High | **Severe** (disqualifying) | 6/7 (failed count on 018r) |

## Evidence (verified against scans)

**gemma3:27b — best recovery, faithful, ZWNJ-aware.** Clean, *correct* recoveries:
`نوروش نبیر`→**`کوروش کبیر`** (011r), `وریاچه`→**`دریاچه`** (016r, scan-confirmed), `فلمرو`→**`قلمرو`**,
`تاخت و ناز`→**`تاخت و تاز`**, `ذَ رنام`→**`ذکر نام`**, `بابان`→**`پایان`**, `چشن`→**`جشن`**, `بختگان`,
`زاینده‌رود`, `به دریای خزر`, plus systematic `زا`→`از` and ZWNJ throughout. One real failure mode: it
**guesses heavily-garbled stylized proper nouns** — on the title page 013l it "fixed" `شناخت همی`→`هخامنشی`
(Achaemenid) when the scan clearly reads **`شاهنشاهی`**. That is the asymmetric fluent-but-wrong class — but
it is concentrated on stylized title/heading text and is exactly what the **pixel-gate** (step 3) flags. The
corrector prompt was hardened to abstain on unreadable decorative names.

**qwen3:32b — too conservative; dominated.** Safest on the title (abstained on 013l, no `هخامنشی`), but at the
block level it **leaves most recoverable errors unfixed**: kept `نوروش نبیر`, `بابان`, `چشن`, `زا`, `فلمرو`,
`ذَ رنام`. Its corrected output is barely above raw — defeating the purpose of a correction stage. And it is
**not** hallucination-free: invented `با خصوصیت` (for `اختصار`), `سیالی` (for `میلادی`), `تفاصیل` (for
`نقیصه`), `نمونه کوه دماوند` (for `منظره`). Less recovery *and* nonzero risk → dominated by gemma3.
(Reconciles with `CORRECTOR_REPORT.md`, which favored qwen3 for low over-correction in an *ensemble* setting
**before** a pixel-gate existed; with the gate, recovery is worth more and over-corrections get caught.)

**llama3.3:70b — highest activity, worst faithfulness → reject.** Recovers a lot (`کوروش کبیر`, `اکنون`,
`یکصد`, `قلمرو`) but commits the disqualifying failures for an archive:
- **Foreign-script injection:** wrote Chinese **`百`** (=100) for `یکصد` on 013r[7] (same class as the 2-pass
  Hebrew glyphs).
- **Proper-noun fabrication:** `اسلحه` (weapon) for `استیلاء`, `بوسه` (kiss) for the tribe name, `حسین احمد`
  for the author (scan: **احمد بنی احمد**).
- **Unfaithful transformation:** translated the printed **Latin** footnote `Tiglat Pulasar III …` into Persian
  (020r[7]) — changing what the page prints.
- **Output-contract failure:** returned 14 items for 13 inputs on 018r (guardrail kept raw → zero correction).

## Decisions
- **Keep `gemma3:27b`** in `correct_layout.py` (unchanged model; confirmed by evidence).
- **Hardened the prompt** to keep raw OCR for severely-garbled decorative names/titles instead of guessing
  (targets the lone gemma failure class without touching its prose recovery).
- Re-run `correct_layout.py` over all non-dup pages, then run the pixel-gate (step 3) — the gate is what makes
  gemma3's aggressive (high-recovery) corrections trustworthy by colouring the unsupported ones.

## Caveat
Judge is Claude vs the scan (no independent ground truth); per-block counts are directional on 7 pages. But the
*kind* of failure is unambiguous and reproducible (temp 0): llama injects non-Persian scripts and fabricates
names; qwen under-corrects; gemma recovers well with one gateable guess-class. The ranking is robust to the
small sample because it turns on failure *type*, not narrow score margins.
