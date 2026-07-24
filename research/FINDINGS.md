# Research findings — models & methods behind bazkhan

This is the polished synthesis of roughly a month of hands-on experiments that produced
bazkhan's pipeline. Everything here was measured on the demo book — a degraded 1967
Persian print (راهنمای تاریخ شاهنشاهی ایران) with dense RTL index tables, Persian digits,
ZWNJ, stylized display lettering, maps and genealogy charts — **not** on leaderboards.
The raw, unpolished lab reports live in [`notes/`](notes/); to trial a new model on your
own book, see [`HOWTO_TRIAL.md`](HOWTO_TRIAL.md).

## The shipped configuration and why

| Role | Model | Why it won |
|---|---|---|
| Layout-OCR (default engine) | `qwen3-vl:32b-instruct` | Only local model that emits layout blocks + bboxes + text in one pass at usable Persian quality. Beats every trialed specialist on degraded Persian. |
| Layout-OCR (alt engine, `--engine surya`) | `surya-ocr-2` (datalab) | Beat qwen on degraded TOC/index tables and proper nouns (2–3× more correct royal names, lower garble rate on every full page tested); ties on plain body. Degrades layout *structure* though — so it's an option, not the default. |
| Corrector | `gemma3:27b` | Task-specific bake-off vs `qwen3:32b` (too conservative, under-recovers) and `llama3.3:70b` (injects Chinese/Hebrew glyphs, fabricates names, breaks the output contract). |
| Detect (error flagging) | `gemma4:e4b` | ~5× faster than gemma3:27b at the same ~70% precision (different error mix). Locating errors is a small-model-friendly job; authoring text is not. |
| Escalation | Claude (Sonnet-tier bulk, best-tier residue) | On 24 escalation-flagged blocks: Sonnet ≈0.75 mean word-level agreement with the best reference reading on the hard subset; the local chain's corrected text ≈0.18; Haiku ≈0.08 (unusable). |

## The five load-bearing insights

1. **Every text corrector hallucinates fluent-but-wrong Persian on degraded print.**
   The design answer is structural, not model choice: keep raw text forever, highlight
   every change, lock digits, guard against script injection, verify changed blocks
   against the pixels, and let genuinely ambiguous words be a click-to-choose selector
   instead of a silent guess.

2. **LLM = judge/selector, never free-text author.** Asking a model to *locate* an error
   (detect stage), *choose* between two readings (ensemble correction), or *verify*
   against pixels (gate) is robust. Asking it to *rewrite* degraded stylized Persian
   reliably produces confident corruption — the calligraphy experiment turned a dynasty
   name into بسم الله الرحمن الرحیم and "BC" into "AH". A deterministic repair
   (titlefix, from PDF metadata) beat the VLM on the single most visible block in the book.

3. **Degraded Persian OCR is a genuinely distinct, hard problem.** Perso-Arabic CER runs
   >10% where Latin is <2%. Nothing transfers from general or Arabic leaderboards:
   every "SOTA OCR model" we trialed on real pages lost to the anchor (see the graveyard
   below). Model swaps must be re-benchmarked on Persian digits, ZWNJ, and dense RTL
   tables, on your actual book.

4. **Resolution is a first-order lever; preprocessing is not.** 4096px long-edge is the
   sweet spot (3000px measurably worse, ~5300px makes models loop). The biggest OCR
   accuracy win came without any model swap: re-read each paragraph from a high-res crop
   and let the corrector cross-vote the two readings — but *paragraphs only*; blanket
   block-zoom hallucinated on 49/63 short stylized blocks in an adversarial audit.

5. **Local models plateau; escalation is what breaks the ceiling.** The local chain knows
   *which* blocks it is unsure about (gate verdicts, suspect words, stylized types) and
   sends only those to Claude, lifting them from ≈0.18 to ≈0.75 agreement with the best
   reference reading. How many blocks that is depends entirely on print quality: on
   degraded letterpress it's roughly half the blocks (58% on the demo book, 53% on a
   second book's front matter); on clean modern typesetting far fewer. What the hybrid
   *always* saves is everything else Claude never has to do: per-page layout+bbox
   detection, the zoomed second-opinion pass, correction, pixel verification, and error
   detection — all local. (The viewer's click-to-choose word selector is a different,
   much sparser signal: ~5% of words.)

## The model graveyard (all trialed hands-on; see notes/ for data)

| Candidate | Verdict on degraded Persian |
|---|---|
| PaddleOCR-VL (via deepseek-ocr.rs, Metal) | Degenerate junk on dense TOC (`-1 -1 -2 …`), empty on prose, at every resolution. |
| DeepSeek-OCR / -OCR 2 | 149% / ~418% CER out of the box (degenerate repetition); Persian fine-tune ~60% CER — still poor. |
| dots.ocr | Deprioritized: Qwen2 lineage below the anchor, heavy activations. |
| glm-ocr (Ollama) | Echoes the prompt, hallucination loops — unusable. |
| CHURRO-3B (historical-VLM) | Looked great on 4 curated crops, collapsed on 11-block validation (loops on dotted leaders, truncates). |
| Chandra OCR 2 (MLX) | Loops chat markers; corrupts a critical printed digit (۵۶۷۱→۹۷۱۰). |
| Persian Qwen3-VL 2B / Khanandeh / Qari | Degenerate on full pages; drop or corrupt digits on clean crops; Arabicized output. |
| Bina-0.1 (surya-ocr-2 fine-tune) | Promising *when driven on Surya's native prompt contract*; not yet A/B'd — the harness lesson: task-specialist models need their training-time prompt, not your generic one. |
| Two-pass layout-OCR (text and bbox split) | Published claim didn't transfer: deterministically corrupted a proper noun 19× and injected Hebrew on cleaner pages. Single call kept. |
| llama3.3:70b as corrector | Fabricates names, translates Latin footnotes, injects foreign glyphs, breaks the output contract. |
| Haiku-tier escalation | 0.08 agreement — ruled out. |

6. **Verify the expensive tier too — with pixels, not text.** On the first second-book
   run, one Sonnet batch agent shuffled its filename↔reading assignments across two pages
   (correct text, wrong blocks) and normalized the printed فرغامسی into the more familiar
   فرغانه‌ای. Both are invisible to text-level review. A best-model pass over all stylized
   crops plus an 8-crop random spot-check caught both at a few percent of the escalation
   spend; batch prompts now force per-file filename↔text pairing. (12 stylized crops
   checked: 11/12 of Sonnet's readings were pixel-perfect; random sample: 7/8.)
   The demo book's full production run then quantified the error surface: Sonnet-tier
   was ~clean on long captions and dynasty headers but **~40% materially wrong on tiny
   chart/coin labels** — inventing plausible king names (کوروش for گودرز, هرمز for
   بهرام), and once hallucinating era-impossible content (a 1371š congress in a 1346š
   book). Most instructive: two *independent* agents agreed on the same wrong reading
   («حکومات» for the usurper گومات) — **agreement between readers is not evidence of
   correctness on hard crops**; only pixel re-verification is. Targeted verify (all
   flagged anomalies + every short label + samples) cost ~31% of the Sonnet spend and
   fixed 61 readings.

7. **Duplicate-scan dedup halves escalation cost.** Both dev books photograph every page
   twice. Escalation prep now detects near-duplicate scan pages (same OCR-text
   similarity as the dedup stage, without touching the manifest) and reads only the
   canonical of each pair; merge mirrors readings onto the twin by type + bbox-IoU
   match (`_ftext_dupcopy`, auditable). On the demo book this cut the remaining
   stylized set from 378 crops to 198.

## Numbers worth remembering

- Gate outcomes over the 74-page prototype: 469 corrections pixel-confirmed (green),
  132 spacing-only, 187 uncertain (amber), 42 where pixels back the raw reading (red).
- Detect-stage precision ceiling ≈70%: distinguishing rare-but-valid words (بذل، وفور)
  from rare garbles (تاغصر) needs a Persian dictionary the project deliberately doesn't
  bundle; flags are soft review hints, so the residual noise is acceptable.
- Surya cost ≈21s/page on an M5 Max vs qwen ≈20s (but qwen emits bboxes in-pass).
- Escalation A/B (24 blocks, 2026-07-21): Sonnet 0.75 / local 0.18 / Haiku 0.08 mean
  word-level agreement with the best-model reference on hard blocks
  ([`score_readings.py`](score_readings.py) is the scorer).

## Still open

- A hybrid engine (qwen structure + Surya table text) yielded zero splices on the front
  matter; revisit when a book's back-index (the content Surya wins on) is in scope.
- The corrector ranking predates newer Persian leaderboard entries; a task-specific
  re-bake-off (recovery AND hallucination scored) is cheap insurance after any model
  refresh.
- No candidate model has published Persian CER on degraded print with Persian digits +
  ZWNJ + dense RTL tables. Until that exists, hands-on trial is the only signal.
