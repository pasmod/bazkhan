> **Raw lab notes.** Written during development of [bazkhan](https://github.com/pasmod/bazkhan)
> on its demo book (راهنمای تاریخ شاهنشاهی ایران, 1967). Kept as-is for the record —
> see research/FINDINGS.md for the polished synthesis. File paths refer to the private
> research workspace and may not exist in this repo.

# Local-model OCR benchmark — راهنمای تاریخ شاهنشاهی ایران

**Goal:** pick **one** local model to restore a 310-page degraded, right-to-left (RTL) Persian book into a faithful HTML/CSS facsimile.
**Scale:** 0–10, weighted by a faithful-HTML rubric (text accuracy, Persian numeral accuracy, layout/reading order, figure handling, hallucination control, usability) and by page type. All ten sampled pages produced output for every model (`pages_ok = 10/10`), so the spread is purely about *quality*, not crashes.

---

## 1. Verdict

**Winner: `qwen3-vl:32b-instruct` (weighted 6.52), but with eyes open.** It is the only model that clears a usable bar: it gets layout, reading order, and figures broadly right (figures 8.1, layout 7.4), honestly flags blank pages as empty, and keeps Persian page numbers mostly intact on dense index spreads. However, adversarial re-checking of its four hardest pages **knocked every one of them down to 3–4/10** because its Persian *text* accuracy is its weakest dimension (5.6): it garbles load-bearing proper nouns (`پهلوی`→`بولوی`, `شاهنشاهی`→`ساهمتشاهی`, `داریوش`→`نوروش`), fabricates author/publisher metadata (`احمد بنی احمد`→`حجتی اصفر`), and corrupts numeric facts (Damavand and elevation figures on the geography page). It is the right pick **only as the front-end of a human-corrected pipeline**, not as a fire-and-forget transcriber. **Runner-up: `qwen3-vl:30b-a3b-instruct` (4.75)** — meaningfully worse and disqualified by catastrophic degenerative loops (a single row repeated 138× on page 7, the entire maps list duplicated 3–4× on page 5), which silently destroy content; prefer the dense 32B over the 30B MoE for this book.

---

## 2. Leaderboard

| Rank | Model | Kind | Weighted | Text | Numerals | Layout | Figures | Halluc. | Usability | Pages OK |
|:----:|-------|------|:--------:|:----:|:--------:|:------:|:-------:|:-------:|:---------:|:--------:|
| 1 | `qwen3-vl:32b-instruct` | general VLM 32B (instruct) | **6.52** | 5.6 | 7.5 | 7.4 | 8.1 | 6.0 | 7.1 | 10/10 |
| 2 | `qwen3-vl:30b-a3b-instruct` | general VLM 30B-MoE (instruct) | 4.75 | 4.7 | 5.3 | 5.4 | 7.2 | 4.9 | 5.5 | 10/10 |
| 3 | `qwen3-vl:8b-instruct` | general VLM 8B (instruct) | 4.38 | 4.1 | 5.2 | 5.0 | 5.8 | 4.5 | 4.8 | 10/10 |
| 4 | `qwen2.5vl:7b` | general VLM 7B | 4.30 | 4.1 | 3.7 | 3.9 | 5.4 | 4.0 | 4.2 | 10/10 |
| 5 | `gemma3:27b` | general VLM 27B | 1.54 | 0.8 | 1.7 | 2.3 | 4.8 | 1.4 | 2.1 | 10/10 |
| 6 | `glm-ocr` | dedicated OCR | 0.36 | 0.2 | 0.0 | 0.4 | 2.5 | 0.0 | 0.1 | 10/10 |

*Higher is better in every column. "Numerals" = faithful Persian/Arabic-Indic digit reproduction; "Halluc." = hallucination control (high = does not invent content).*

---

## 3. Per-model notes (for THIS book)

### 1. `qwen3-vl:32b-instruct` — 6.52 — the only viable base
**Strengths.** Best structural model by a wide margin: highest figure handling (8.1), layout/reading order (7.4), and numeral accuracy (7.5). It correctly emits an *empty* `<div dir="rtl"></div>` for blank pages (page 4 scored 9.9) instead of hallucinating — a key discriminator on this book. On the title/TOC page (page 3, 8.5) it reproduces the structure faithfully.
**Weaknesses (concrete).** Persian text accuracy (5.6) is the bottleneck and adversarial review confirmed first-round scores were too generous — pages 5, 7, 11, 16 were all cut to 3–4/10:
- Proper-noun garble is pervasive and *fatal for an index whose value is its names*: `پهلوی`→`بولوی/بجلوی`, `شاهنشاهی`→`ساهمتشاهی`, `قراقویونلو`→`مره فویونلو`, `داریوش/کوروش`→`نوروش/یوروش`, `اتابکان`→`البکان`.
- Metadata hallucination on the title page (11): author `تألیف احمد بنی احمد` → `تَلِيف حُجْتی اصفر`; publisher `شورای مرکزی جشن شاهنشاهی ایران` → nonsense `شورای مرکزی بچه‌شناختگاه ایران`. It even *contradicts itself* (the correct name survives in the preface signature) and doesn't reconcile.
- Numeric corruption where numbers are the content: geography page (16) gets **all four** elevation figures wrong (Kerman 1600→120, Tabriz 1200→1300, etc.) and on page 7 mis-numbers entries (شاپور «اول» ۶۷→۷۷).
- Reading-order inversion on 2-up spreads: page 5 emits the `ث`-footer page before the `الف`-footer page (RTL order reversed) and drops the `ث` footer entirely; it also hallucinates a `مطالب - ۱` header twice.
- Systematic letter substitution in body text (page 11: `که`→`ده` throughout the preface).
**Bottom line:** trustworthy *scaffolding*, untrustworthy *characters*. Pair with human correction.

### 2. `qwen3-vl:30b-a3b-instruct` — 4.75 — same family, worse, and unstable
**Strengths.** Decent figure handling (7.2); on the simple TOC-title page (3) it tracks the 32B closely (8.5). Main reading order of running prose survives (preface on page 11 kept all 11 paragraphs in order).
**Weaknesses (concrete).** The MoE variant is **prone to degenerative loops that delete content**:
- Page 7: the row `معراب سسجد شاه / ۱۴۰` is repeated **138 times**, the HTML is truncated mid-tag (unterminated, invalid), and ~10 real figure entries at the tail are lost → adjusted to **1/10**.
- Page 5: the `عکسها` photo table is fabricated by repeating the entire maps list 3–4× (the real ~7 photo entries never appear) → adjusted to **2/10**.
- Hallucinated handwriting on page 11 (invented Persian passed off as a transcription of the cursive dedication); dropped folio marker `ز`; omitted Faravahar emblem.
- Page 16: the **entire left-page map of Iran is missing** (no figure, no labels), Damavand `۵۶۷۱`→`۶۷۱`, both section headings wrong.
- Word-level garble worse than the 32B (`شاهنشاه آریامهر`→`شانه‌شاه آربانه`, `سکه شاپور`→`سکه تاپیور`).
**Bottom line:** the loops are a silent data-loss hazard on exactly the dense index/figure pages this book is full of. Do not use.

### 3. `qwen3-vl:8b-instruct` — 4.38 — too small for the script
Cheapest of the "instruct" line and the structure instinct partly survives (TOC-title page 3 scored 9.0), but text accuracy (4.1) collapses on anything hard. On the cover (page 1, 2.7) it fabricated the dedication wholesale (`شمس‌الدین فرمانفرما`, an invented name) and dropped the photo. On the blank page it wrote `[ناخوانا]` ("illegible"), wrongly implying content exists. On the TOC table (5) dynasty names dissolve (`سلجوقیان`→`نخجوان`-class errors, `طاهریان/صفاریان`→`طاهراب/صافابن`) and it invents filler rows (`میباشد`). Note one facsimile-specific defect: it emits Arabic-Indic digits (`١ ٢ ٣`, U+066x) instead of the source's Persian digits (`۱ ۲ ۳`, U+06Fx) — same values, wrong glyph variant. Not enough headroom for degraded nastaliq.

### 4. `qwen2.5vl:7b` — 4.30 — weakest numerals, dirty output
Statistically tied with the 8B but with the worst numeral score (3.7) of the qwen family and messy I/O. It **invents page numbers out of nothing** (`۱۰۳`/`۱۰۴` on the textless cover; `۱۹۳۰` on the blank page), wraps output in stray ```` ```html ```` fences that must be stripped, and fabricates 15 `<figure>` elements for TOC text rows that are not figures. Proper-noun corruption is heavy (`سلجوقیان`→`نخجوان`, `خوارزمشاهان`→`حوارزنشاهان`, `آل زیار`→`آل زبیر`) and digits drift (`۲۱۵`→`۲۱۰`, `۲۴۴`→`۳۶۴`). Older generation; superseded by the qwen3-vl line.

### 5. `gemma3:27b` — 1.54 — confident fabrication
Despite 27B parameters it is **dangerous on this book** because it hallucinates fluent, plausible Persian. On the blank page it invented a full nine-row table of contents about Arabic grammar (علم نحو) with fabricated page numbers — content with *zero* source basis, wrapped in clean RTL HTML so the fabrication "looks authentic." On the TOC table (5, 0.6) it produced an entirely invented index about hadith-narrator science (علم رجال) and emitted **zero digits** for a page dense with page numbers. It also silently substitutes real words (`مندرجات`→`محتویات`, `عکس‌ها`→`جداول`). Text accuracy 0.8. Unusable, and worse than a low score implies because the errors are camouflaged.

### 6. `glm-ocr` — 0.36 — broken on this script
The only dedicated-OCR entry and dead last on every axis (numerals 0.0, hallucination control 0.0). It collapses into degenerate repetition loops (the same `<div>` block ~90× on the cover, a fabricated `Name/Age/Nationality/Occupation` English table repeated ~40× on the blank page), injects Chinese characters into Persian numerals (`۱۰七十`), and produces ~1200 lines of empty code fences. Every transcription is fabricated (`محمد بن محمد بن عبدالله`, a generic name chain). Whatever it was trained on, it is not this degraded Persian; exclude entirely.

---

## 4. Recommended restoration pipeline

**Model:** `qwen3-vl:32b-instruct`, run as the OCR front-end of a **human-in-the-loop** workflow. It is the only model whose structural output (layout, figures, blank-page handling, page numbers) is reliable enough to be worth correcting rather than redoing. Budget a manual proofreading pass for every page — its weakness is precisely the characters, which only a Persian reader (or a second LLM pass on the *text*) can fix.

**Image resolution.** Feed the **highest-resolution scans** available — the high-res sources used by the adversarial judges live at `pages/p-XXX.png` (the down-sampled `judges/p-XXX.png` set was demonstrably harder to read). Persian nastaliq with ZWNJ (نیم‌فاصله) and dense small page numbers needs the pixels. Do not down-scale before OCR.

**Pre-processing — split and de-duplicate first.**
1. **Split 2-up spreads.** Several "pages" are physical two-page spreads (pages 5, 7, 16). The 32B reverses RTL reading order across a spread (emits the `ث` page before the `الف` page) and drops footer markers. **Cut each spread into two single pages along the gutter before OCR**, and process the right (`الف`) page before the left in RTL order. This removes an entire class of reading-order and dropped-footer errors at the source.
2. **De-duplicate near-identical scans.** The sample includes blank and near-duplicate pages; run a perceptual-hash / SSIM dedup pass so blanks and repeats aren't re-OCR'd and double-counted.

**Prompt / output format.**
- Request a **single-page HTML fragment**: a `<div dir="rtl">…</div>` wrapper, semantic `<table>` for index/TOC grids, and **literal transcription** — explicitly instruct it to **preserve the source even when it looks like a typo** (e.g. the original mis-numbers a TOC item `۲`; every model "corrected" it to `۳`, which is *unfaithful* for a facsimile).
- **Pin Persian digits (U+06Fx)**: forbid Arabic-Indic (U+066x) and Latin digits — the 8B and glm-ocr both drift to the wrong digit script.
- **Preserve ZWNJ:** require نیم‌فاصله in plural/compound forms (`نقشه‌ها`, `نسب‌ها`); the model routinely flattens these to spaces.
- **Ban code fences** in the output (post-strip ```` ```html ```` defensively regardless).
- **Blank pages:** instruct it to emit an empty RTL container and nothing else — this is a 32B strength, lean on it.

**Figures → placeholders, never descriptions.** Keep every figure as a positioned placeholder (`<figure><!-- p-XXX fig N --></figure>`) plus a literal transcription of any visible caption text. Do **not** let the model write descriptive captions: across models, "described" captions are where invented detail creeps in (cover photo "دو زن و دو مرد", `[توضیح: تصویر کوه]`). Re-attach real images by hand from the scans.

**Post-OCR correction (the load-bearing step).**
- **Proper-noun lexicon pass.** Build a glossary of the recurring dynasties/persons/places in this book (`پهلوی`, `شاهنشاهی`, `قراقویونلو`, `آق‌قویونلو`, `داریوش`, `کوروش`, `اتابکان`, `سلجوقیان`, `خوارزمشاهان`, …) and fuzzy-match/auto-correct the known garbles (`بولوی`→`پهلوی`, `ساهمتشاهی`→`شاهنشاهی`). This recovers the index's actual value.
- **Numeric verification.** For TOC/index pages, sanity-check page numbers against monotonicity and the book's real page count; flag off-by-~100 jumps (the 32B wrote `۲۱` for `۱۳۷`). For body facts (elevations, dates) flag any digit run for human review — the model corrupts these confidently.
- **Validate HTML** per page (well-formed, terminated tags) to catch the loop/truncation failure mode early, even though it is rarer on the 32B than the 30B MoE.

---

## 5. Caveats

- **Small, skewed sample.** Scores are computed over ~10 pages per model and the adversarial pass deep-checked only the top 2 on 4 hard pages (cover, two TOC spreads, a title+preface, a geography spread). The book is 310 pages; **running body-prose pages** (the bulk of the book) were under-represented versus covers/TOC/blank. Real-world weighted scores on plain paragraphs may differ — likely *better* for text-heavy pages, since the hardest sampled pages were dense indexes.
- **The judge can be wrong, and was too generous.** Adversarial verification cut the 32B's hardest pages from first-round scores to 3–4/10 and the 30B's to 1–5/10 — so the *weighted leaderboard numbers above are optimistic* for the dense pages. Treat 6.52 as a ceiling, not an expectation, on index/title material. Conversely, some flagged "errors" are debatable facsimile-fidelity nits (ASCII hyphen vs Persian `ـ`, dropped heading underline) rather than content failures.
- **Ground-truth uncertainty on hard inputs.** Some sources are genuinely ambiguous (faint cursive handwritten annotations on page 11, a dark cover photo). Where the judge asserts a "correct" reading of barely-legible script, that reading is itself somewhat uncertain — penalize hallucination, but don't over-trust the reference on those specific elements.
- **No toolchain blocks observed.** Every model ran on all sampled pages (`pages_ok = 10/10`); nothing was excluded for failing to load. `glm-ocr` "ran" but is functionally broken on Persian, which is a capability failure, not a toolchain one.
- **Not tested:** throughput/latency and VRAM cost per page (the 32B is the largest dense model here and will be the slowest — relevant at 310 pages); quantization sensitivity; whether a two-pass approach (32B for layout + a separate Persian-specialist for text) beats single-model; and any cloud baseline. The recommendation is "best *local* model for faithful structure," not "best possible OCR."