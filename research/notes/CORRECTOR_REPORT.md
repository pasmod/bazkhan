> **Raw lab notes.** Written during development of [bazkhan](https://github.com/pasmod/bazkhan)
> on its demo book (راهنمای تاریخ شاهنشاهی ایران, 1967). Kept as-is for the record —
> see research/FINDINGS.md for the polished synthesis. File paths refer to the private
> research workspace and may not exist in this repo.

# Local OCR-corrector benchmark — راهنمای تاریخ شاهنشاهی ایران

Picking ONE fully-local corrector for the PDF→HTML pipeline (no commercial models). The corrector ingests an ensemble of local-VLM OCR transcripts plus a Persian glossary and emits corrected Persian. We score on a 0–10 **faithful** scale (how much of the page is recovered), **lift** vs the raw uncorrected baseline, and two diagnostic counts per page: **over_corrections** (plausible-but-wrong "fixes" — the key risk) and **real_fixes** (genuine recoveries). Averaged over 4 pages.

## Verdict

**Use `qwen3:32b`.** It is the best balance of recall against the dominant risk — fluent-but-wrong "fixes." Correction *does* beat raw: every corrector lifts faithfulness above the raw `qwen3-vl:32b` baseline (4.75), and the baseline already shows 2.5 over-corrections/page with zero real fixes, so "do nothing" is not actually safe. Three models tie for top faithfulness (`llama3.3:70b`, `qwen2.5:32b`, `gemma4:12b`, all 5.75), but they buy that recall by hallucinating: `llama3.3:70b` averages **9.5 over-corrections/page** (worst of the field) and leaves the most residual errors (22.75/page) despite being the largest model — no payoff for its size. `qwen3:32b` recovers nearly as much (5.5 faithful, +0.75 lift) while cutting over-corrections to **4.75/page (about half the leaders)** and leaving the fewest errors remaining (9.75/page) of any working model. Its damage is also concentrated in one repeatable, gateable pattern (the `اتابکان`→`البکان` substitution) rather than scattered name invention. For a faithfulness-critical archival pipeline, a model that *invents* fluent Persian is worse than one that leaves a visibly broken token for a human to catch — so we trade a little raw recall for substantially fewer silent errors.

## Leaderboard

| Rank | Model | Faithful (0–10) | Lift vs raw | Over-corrections /pg | Real-fixes /pg |
|-----:|-------|:---------------:|:-----------:|:--------------------:|:--------------:|
| 1 | **qwen3:32b** ✅ | 5.50 | +0.75 | **4.75** | 4.50 |
| 2 | qwen2.5:32b | 5.75 | +1.00 | 7.00 | 6.00 |
| 3 | gemma4:12b | 5.75 | +1.00 | 7.50 | 5.75 |
| 4 | gemma3:27b | 5.25 | +0.50 | 6.25 | 4.50 |
| 5 | llama3.3:70b | 5.75 | +1.00 | **9.50** | 9.25 |
| — | raw qwen3-vl:32b (baseline) | 4.75 | 0.00 | 2.50 | 0.00 |

Ranked by recall-vs-over-correction balance (near-top faithful at the lowest over-correction and residual-error cost), not by faithfulness alone. The top three score equal faithfulness, so over-corrections and errors-remaining are the tie-break — and `qwen3:32b` wins both.

## One line per model

- **qwen3:32b — chosen.** Best balance: 5.5 faithful / +0.75 lift with the lowest over-corrections (4.75) and fewest errors remaining (9.75); recovers the p13 title block + preface cleanly. Main risk is the single repeated `اتابکان`→`البکان` substitution and a few proper-noun slips (علیاحضرت شهبانو فرح → "علاقه‌مندی به نو فرح", author fabricated on p13) — gateable, but guardrails remain mandatory.
- **qwen2.5:32b — close #2, more aggressive.** Highest real-fix rate among the 32B class (6.0) and full +1.0 lift, but 7.0 over-corrections/page: fabricated author `حُجْتِی اصْمَر`, an invented `مکرّر — راوند`, and flipped dynasties (صفاریان→صفویان); also mangles several page ranges (۱۳۴-۱۳۶ vs scan ۱۳۲-۱۳۳).
- **gemma4:12b — cheapest, most systematic hallucinator.** Tied-top faithful (5.75) and good real-fixes (5.75), but rewrites every `شاهنشاهی`→`سامان‌شاهی` (~9 lines) plus invented clean phrases (منابع و مآخذ → "عنوان‌ها و خلاصه‌ها"); 7.5 over/page. Confident and fluent — unsafe without a gate, but attractive on cost if one is in place.
- **gemma3:27b — middling and context-inconsistent.** Faithful 5.25 / +0.5 lift, 6.25 over/page; notably it *knew* the right author later in the document (احمد بنی‌احمد on a body line) yet still hallucinated `حُجتی اصمر` on the title page — hard to trust. Wholesale photo-caption invention (شاهزاده اشکانی → "نقد زرتشت").
- **llama3.3:70b — highest fixes, worst risk.** Most real-fixes (9.25) and cleanest prose paragraphs, but the worst over-correction rate (9.5/pg) and most errors remaining (22.75); invents royal names and a fabricated author byline. A 70B model whose recall advantage is erased by hallucination — skip it.
- **raw qwen3-vl:32b (baseline) — honest but unrepaired.** 4.75 faithful, 26 errors/page, zero real fixes; over-corrections low (2.5) because nearly every error is a visibly broken token (کوروش کبیر → "نوروش چبر"), though a few read fluent-but-wrong (صفاریان→صفاییان). Confirms correction is worth running — with guardrails.

## Recommended local pipeline + guardrail

1. **Ensemble OCR:** run multiple local VLMs (e.g. `qwen3-vl:32b` + others) per page and pass all transcripts as candidates so the corrector can cross-vote.
2. **Corrector + glossary:** `qwen3:32b` + the Persian glossary, instructed to prefer glossary spellings for known proper nouns/dynasties and to *abstain* (keep the raw token) when unsure rather than invent.
3. **Confidence gate / VLM re-read of changed spans (the over-correction suppressor):** diff the corrector output against the consensus OCR. For every span the corrector *changed* — especially proper nouns, dynasty names, honorifics, and digit ranges — run a cheap local-VLM re-read of just that crop and accept the change only if the re-read agrees; otherwise fall back to the raw token. This directly attacks the failure mode every model shares (confident rewrites with no pixel support).
4. **Glossary hard-lock:** treat glossary entries (`اتابکان`, `شاهنشاهی`, `صفاریان`, `پهلوی`, کوروش/داریوش, etc.) as a whitelist — block substitutions to off-glossary fluent neighbors (the `اتابکان`→`البکان` and `صفاریان`→`تغلبیان` class).
5. **Numbers pass:** page numbers and date ranges are a distinct, frequent error class; gate digit spans separately against the VLM re-read.

## Caveats

- **Small sample:** only 4 pages; per-page over_correction/real_fix counts are noisy and the ~0.25 faithful gaps are within sampling noise. The qwen3 tie-break rests on its lower over-correction and residual-error counts, not a decisive faithfulness lead — treat the leaderboard as directional.
- **Judge is an offline reference:** scores come from comparing candidates against a fixed reference/scan, not a live ground-truth re-transcription; systematic judge bias would shift all models together, especially on faint print and ligature-heavy words.
- **TOC vs prose differ sharply:** p5 is a dense table-of-contents (فهرست) — short isolated proper nouns and page numbers, which inflates both garble and hallucination rates; p13 is title/preface prose where models behave better (qwen3 and qwen2.5 recover long title strings well). A single corrector choice trades off across both regimes — consider routing TOC pages through a stricter gate than prose. Re-validate on a larger prose sample before locking the pipeline.
- **Over-correction is the asymmetric cost:** a residual garble is visibly wrong and recoverable downstream; a fluent fabrication (wrong author, wrong dynasty) reads as correct and silently corrupts the corpus. The ranking weights this risk deliberately.
