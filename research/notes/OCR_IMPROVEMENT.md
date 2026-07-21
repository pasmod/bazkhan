> **Raw lab notes.** Written during development of [bazkhan](https://github.com/pasmod/bazkhan)
> on its demo book (راهنمای تاریخ شاهنشاهی ایران, 1967). Kept as-is for the record —
> see research/FINDINGS.md for the polished synthesis. File paths refer to the private
> research workspace and may not exist in this repo.

# OCR-accuracy improvement — block-zoom second opinion + ensemble correction

**Problem:** "many words detected wrongly." The single whole-page VLM pass (`qwen3-vl:32b-instruct`) garbles
words and especially **digits** on the dense, thin-stroked 1970s print.

## Diagnosis
- The OCR input is **~3560px long-edge** (below the 4096 the model wants) and the scans are already **clean
  high-contrast** (94% white / 4% black, ~1% mid-gray) — so contrast/binarization/denoise do **not** help.
  The errors come from **too few pixels per character** when the whole page is read at once.
- Control: re-OCR the whole page upscaled to 4096px → fixed only a word or two and even added a Latin glitch.
  Raw resolution is **not** the lever; **block isolation + zoom** is.

## Experiment 1 — block-zoom re-OCR (per-block crops, upscaled ~3×)
`scripts/ocr_zoom_exp.py` on 5 hard pages, then an **adversarial workflow** (`ocr-zoom-judge`, 63 differing
blocks × judge + independent skeptic re-judge, scored against the scan crops):

| block type | zoom better | page better | takeaway |
|---|---:|---:|---|
| paragraph | 22 | 19 | barely better by count, **but the wins are big** (digits + hard words) |
| heading | 1 | 11 | zoom **loses** (hallucinates on stylized display type) |
| title | 0 | 3 | zoom loses |
| caption | 0 | 2 | zoom loses |
| page_number | 0 | 1 | zoom loses |

Zoom **introduced errors in 49/63 blocks** (40 hallucinated words, 23 spurious diacritics, 13 digit changes,
9 foreign-script, 6 truncations, 4 boundary-bleeds). **So a blanket switch to block-zoom is unsafe** — same
fluent-but-wrong trap the project avoids. *But* zoom is decisively better where the whole-page pass is worst:
e.g. elevations the page read `۱۹۰/۱۵۰/۱۳۰۰` (0/3 right) zoom read `۱۶۰۰/۱۰۵۰/۱۲۰۰`; recovered `استیلاء`,
`قلمرو`, `یارای`, `الوند`, `قله`, `کهن`.

## Experiment 2 — ensemble correction (the adopted solution)
Don't replace with zoom; give the corrector **both** readings and let it cross-vote (`scripts/correct_ensemble_exp.py`,
then folded into `correct_layout.py` + `bookpipe.py`). The language model keeps `کوههای ایران` over zoom's
`کومپانی امران`, but takes zoom's correct elevations/`استیلاء`. **Routing (from the per-type judgment):**
- **paragraph blocks with a `text_zoom`** → **ensemble** (page A + zoom B), digits may follow either source.
- **headings / titles / captions / tables / page-numbers** → **single-candidate** (page only) — zoom hurts these.

**Guards** (`zoom_ocr.py` + corrector): neighbour-aware crop (no boundary-bleed), strip tashkil the print
lacks, drop a zoom candidate that injects foreign script or whose length is <0.5× / >1.7× the page reading,
and refuse a corrected digit that matches neither source.

## Result (verified on 016r / 020r, gate-coloured)
Body paragraphs recovered `قله دماوند ۵۶۷۱ متر` (was `کله…۵۷۷۱`), elevations `۱۳۰۰/۱۰۵۰/۱۲۰۰/۷۰۰`,
`دریائی کهن` (was `نهن`), `الوند/یزد/بارز`, `کشتی‌های…در آن`, `زاینده‌رود`, `استیلاء?`, `یارای`, `پادشاهان`,
`قلمرو`, `۷۱۳` — **almost all pixel-confirmed green by the gate** — while headings `دریاچه‌های ایران` /
`رودهای معروف ایران` stayed correct and the title/Latin caption were protected. Trade-off: the length-guard
occasionally drops a paragraph's zoom (falls back to page-only = no improvement, not a regression).

## Low-confidence 3-option selector (reader-in-the-loop)
Degraded Persian has an irreducible error floor, so instead of forcing one guess we **surface the disagreement**.
We already produce multiple independent readings per word — whole-page OCR, block-zoom, the corrector pick, and
the gate's pixel re-read (`gate_raw`). `candidate_html` (in `build_layout_viewer.py` + `bookpipe.py`) renders each
word where those readings **disagree and the gate doesn't confirm one** as a sparse dotted-underline **selector**
of up to 3 distinct candidates (default = corrector pick); the reader clicks to choose, saved in localStorage.
Toggle: **گزینه‌ها / options**.

- **Selector rate: 4.7% of words** (292/6259) — sparse, so reading stays easy; concentrated on TOC proper nouns,
  titles, and dense index pages (the genuinely hard set). `scripts/opt_extract.py` measures this.
- **recall@3 = 69%** (adversarial workflow, 284 legible uncertain words): the correct reading is among the 3
  options 69% of the time; default-correct 41% on these hardest words (the confident 95% of words are already
  correct). 8 words were judged truly illegible.
- **Misses are recurring proper nouns** the OCR garbles identically every time (`کوروش`, `کبیر`, `هخامنشی`,
  `تمثال`, `علیاحضرت`…). Fix: an **auto-built book lexicon** (`build_lexicon` — frequency of the book's own
  confident words, no hardcoded glossary) proposes a recurring term as an extra candidate when it's edit-close to
  a reading. On the 26-page sample it recovers ~11/23 of the misses; **recurrence (and thus recall) grows with
  book size**, so this is much stronger on a full 310-page book. Generalizes to any Farsi book.
- **Scope:** selectors cover prose/headings/captions. Dense **table cells** still render via the table path
  (no per-cell selector yet) — a noted follow-up.

## Pipeline
- Prototype: `zoom_ocr.py` → `correct_layout.py` (ensemble) → `gate_layout.py` → `build_layout_viewer.py`.
- Production: `bookpipe.py --stage render,segment,layout,zoom,correct,gate,dedup,build` (new optional `zoom` stage;
  `correct` auto-ensembles paragraphs that have a zoom reading).
- Cost: ~1 extra VLM call per body paragraph + per-block ensemble correction. Quality-for-compute trade; the
  gate still flags the residual digit/word changes for review.
