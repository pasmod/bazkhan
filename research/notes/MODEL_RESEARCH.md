> **Raw lab notes.** Written during development of [bazkhan](https://github.com/pasmod/bazkhan)
> on its demo book (راهنمای تاریخ شاهنشاهی ایران, 1967). Kept as-is for the record —
> see research/FINDINGS.md for the polished synthesis. File paths refer to the private
> research workspace and may not exist in this repo.

# MODEL_RESEARCH.md — "are we using the wrong model?" (deep research, mid-2026)

Multi-source web research (103 agents, 21 sources fetched, claims adversarially verified 2-of-3).
**Bottom line (original): we are NOT using the wrong OCR model.** Keep `qwen3-vl:32b-instruct` as the anchor.
**↳ REVISED 2026-06-19 (hands-on trial, see UPDATE below): `surya-ocr-2` BEATS the anchor on this book's degraded
TOC/index tables + proper nouns (ties on body) → shipped as `bookpipe.py --engine surya`.** Qwen stays the general
default; Surya is the targeted upgrade. The corrector remains the more open decision. This space moves monthly.

## Verdict

| Question | Verdict | Confidence |
|---|---|---|
| Swap the OCR/layout model? | **Qwen default; add `--engine surya` (surya-ocr-2) — wins on degraded TOC/index + names, ties on body** (hands-on 2026-06-19) | revised |
| Swap the corrector? | **Open** — `gemma3:27b` is fine but unproven for *post-OCR*; bake-off needed | medium (2-1) |
| Are dots.ocr / PaddleOCR-VL runnable now? | **Yes, via `deepseek-ocr.rs`** (Rust/Candle/Metal) — but junk on Persian | high (3-0) |

## UPDATE (2026-06-19) — hands-on trial REVISES the OCR-anchor verdict

Searched current SOTA, then **ran the candidates on this book's own pages** (not leaderboards):
- **`glm-ocr` (local Ollama): ❌** echoes the prompt and hallucinates loops on Persian — unusable.
- **CHURRO-3B (`stanford-oval/churro-3B`, historical-VLM): ❌ over-promised, collapsed on validation.** A curated
  4-crop sample looked great (reads `آریامهر`), but the broader 11-block test reversed it: it **loops on dotted-leader
  TOC lines**, truncates blocks to one word, hallucinates repeated page numbers; ~40-56s/crop at full res. Real but
  isolated strength (royal names); not dependable. (via `uv tool install churro-ocr`.)
- **Surya OCR 2 (`datalab-to/surya-ocr-2`, local llama.cpp/Metal): ✅ VALIDATED WIN on the hard content.**
  Full-page head-to-head vs `qwen3-vl:32b-instruct`: **lower garble rate on every page**; **2-3× more correct royal
  names** on TOC/index (`آریامهر`/`رضاشاه`/`اتابکان` where qwen gives `آردابهمر`); reads the *whole* index; layout-aware
  (blocks + bbox + reading order, skips figures). On **random plain body pages the two roughly tie**. Full 118-page
  book validated (~21s/page). **Shipped: `bookpipe.py --engine surya`** (`surya_layout_stage` + adapter `SURYA_LABELMAP`,
  bbox→0-1000, html→text, dotted-leader TOC → `title | page`; downstream `correct`/`detect`/`build` unchanged).
  Caveats: ties (not wins) on body; new deps (`uv tool install surya-ocr` + `brew install llama.cpp`; weights OpenRail-M);
  **still can't read the stylized handwritten heading** (the wall). **Best use = hybrid** (Surya table/index, qwen elsewhere).
- Web benchmarks (Qianfan-OCR / Qwen3-VL reports) confirm **Qwen3-VL beats dots.ocr & PaddleOCR-VL on *multilingual* OCR**
  (CCOCR-multilan 74.2 vs 47.2 vs 45.5) — the anchor is the right *general* default; specialists win on structure, not
  non-Latin text. So: qwen = general default, surya = targeted upgrade for degraded tables/index.

## Findings

1. **KEEP qwen3-vl:32b-instruct (OCR anchor).** It natively emits exactly what the reconstruction needs —
   element-level bounding boxes (QwenVL-HTML) + LaTeX tables (QwenVL-Markdown) — and no verified local model
   beats it on degraded Persian. *Actionable caveat (the report's claim):* it's measurably worse when asked
   for **text AND bbox in one prompt** → use **two passes**. Source: Qwen3-VL Technical Report
   [arXiv:2511.21631](https://arxiv.org/pdf/2511.21631).
   **TESTED ON THIS BOOK — the two-pass split LOSES (`eval/TWOPASS_AB.md`).** A dedicated content pass helps the
   *messy* pages it can re-read (016r: `وریاچه`→`دریاچه`, +ZWNJ) but is *unstable* on the rest: on the cleaner
   020r it deterministically (temp 0) turned the page's central proper noun `ماد`→`مام` on all 19 occurrences
   and injected Hebrew glyphs; on 019r it merged words and dropped ZWNJ. That is the asymmetric fluent-but-wrong
   failure the project most wants to avoid. **Verdict: keep single-call OCR; recover errors in the guardrailed
   corrector + pixel-gate**, not an unguarded second OCR. The arXiv claim may hold for general benchmarks but
   does **not** transfer to this degraded Persian print.

2. **dots.ocr & PaddleOCR-VL now run on Apple Silicon** via **[deepseek-ocr.rs](https://github.com/TimmyOVO/deepseek-ocr.rs)**
   (pure Rust/Candle, optional Metal, FP16). Build `cargo build -p deepseek-ocr-cli --release --features metal,accelerate`;
   run `--device metal --dtype f16`. **TRIALED — PaddleOCR-VL is NOT adoptable for this Persian book (`eval/PADDLEOCR_TRIAL.md`).**
   The engine works great (Metal load 224 ms, 280 tok/s prefill) but PaddleOCR-VL outputs **degenerate junk** on the
   dense Persian TOC (`-1 -1 -2 …`) and **empty** on prose at every resolution — vs the anchor's faithful
   `عنوان | صفحه` table. Confirms the DeepSeek-OCR-family Perso-Arabic weakness (#3). **Keep `qwen3-vl:32b-instruct`
   for tables.** DotsOCR deprioritized (Qwen2 lineage < our Qwen3-VL anchor; ~9 GB + 30-50 GB activations) — engine
   cached, trial on request. (No official PaddleOCR-VL Ollama/GGUF tag exists — that claim was refuted 0-3.)

3. **olmOCR-bench/HF refresh (June 2026): useful leaderboard, not a Persian answer.** `allenai/olmOCR-bench`
   is English-only but has relevant stress sets (`old_scans`, `multi_column`, `long_tiny_text`). Newer candidates
   worth tracking: Chandra OCR 2, Surya OCR 2, LightOnOCR-2-1B, Qianfan-OCR, plus Persian/Arabic Qwen fine-tunes.
   Local trial harness: `scripts/hf_ocr_trial.py`.
   **TRIALED — Chandra OCR 2 MLX runs on Apple Silicon after a processor workaround, but is NOT an anchor upgrade
   for this book.** On `0001r` it loops chat markers and reads `بمناسبت تاجگذاری` as `بناست تا جلداری`; on `0016r`
   it gets some layout/headings but corrupts a critical printed digit (`۵۶۷۱`→`۹۷۱۰`). Use only as a future
   candidate source, never as an ungated replacement.
   **Persian/Perso-Arabic specialists were also trialed (`eval/PERSIAN_HF_TRIAL.md`).** The Persian Qwen3-VL 2B
   model degenerates on full pages and drops digits on clean line crops (`۵۶۷۱`→`۶۷۱`); Khanandeh and Qari are
   empty/slow/Arabicized on full pages and also corrupt the same digit. Do not adopt them as defaults.
   **TRIALED — `Reza2kn/Bina-0.1` (`eval/BINA_TRIAL.md`), a community fine-tune of our own `surya-ocr-2` base:
   WORKS when driven on Surya's training-time contract; promising, not yet adoptable.** First round looked like a
   broken release (3/5 pages looping to the cap) — that was OUR harness: the generic Markdown prompt is
   off-distribution for a task-specialist model (`surya/inference/prompts.py`: "the exact wording is the model's
   training-time contract"). Re-run with the native `high_accuracy_bbox` prompt + `scale_to_fit` sizing → 4/5
   pages clean structured Surya-HTML (dense TOC as a real `عنوان/صفحه` table, correct digits/dates, Latin
   footnotes `Statira/Antigone`); only the calligraphy cover still loops (the known wall). Quality ≈ anchor with
   a different error mix on 5 pages — not yet A/B'd properly. Adoption path: GGUF-convert the merged safetensors
   → `SURYA_GGUF_LOCAL_MODEL_PATH` → unchanged `--engine surya` (transformers/MPS is 10–20× too slow; needs
   `transformers≥5.x` for the new Qwen3.5 arch anyway). Lesson: `hf_ocr_trial.py`'s generic prompt is only valid
   for instruction-tuned generalists — specialist trials must replicate the model's native prompt+preprocessing.

4. **DeepSeek-OCR base is unusable on Persian** — mean CER **149%** out-of-the-box (degenerate repetition);
   Unsloth Persian fine-tune → ~60% CER (still poor, vendor benchmark). DeepSeek-OCR 2 baseline is worse (~418%).
   Source: [Unsloth](https://docs.unsloth.ai/new/deepseek-ocr). → not adoptable without a dedicated fine-tune.

5. **Persian-specialized OCR exists but doesn't fit:** Hezar (CRAFT detector + `crnn-base-fa-v2`) is Persian-native
   but **line-level only, no page layout, no Ollama/MLX** (PyTorch only) — possible niche as a gate line-crop
   cross-check sidecar. QARI v0.2/v0.3 & Baseer are **Arabic-tuned 2-3B Qwen2-VL fine-tunes with zero Persian
   validation** (risk on Persian letters پچژگ, digits ۰-۹, ZWNJ). At most a zero-shot probe of QARI v0.2 (best Arabic CER 0.061).
   Sources: [Hezar](https://github.com/hezarai/hezar), [QARI v0.3](https://huggingface.co/NAMAA-Space/Qari-OCR-v0.3-VL-2B-Instruct).

6. **Persian OCR is a genuinely hard, distinct problem** (Perso-Arabic >10% CER vs Latin <2%) — so model swaps
   must be **re-benchmarked on Persian**, not adopted on general/Arabic leaderboards. This validates the
   ensemble + pixel-gate design. Sources: [SN Comp Sci 2025](https://link.springer.com/article/10.1007/s42979-025-04196-7),
   [KITAB-Bench ACL2025](https://github.com/mbzuai-oryx/KITAB-Bench).

7. **Corrector — open question.** `gemma3:27b` is #2 on the [Open Persian LLM Leaderboard](https://huggingface.co/spaces/PartAI/open-persian-llm-leaderboard)
   (67.85, behind Llama-3.3-70B 70.36) — but that's Persian **QA/reasoning, not post-OCR correction**, and predates
   Qwen3. Newer evidence (PerCoR, [arXiv:2510.22616](https://arxiv.org/abs/2510.22616)) puts **Qwen3-32B (~85.6%)
   above Gemma3-27B (76.3%)**, aligning with our own `CORRECTOR_REPORT.md` (qwen3:32b safest). → run a
   **task-specific bake-off** (qwen3:32b vs gemma3:27b vs llama3.3:70b), scored for recovery AND hallucination.

8. **OCR accuracy improved WITHOUT a model swap — block-zoom + ensemble (`eval/OCR_IMPROVEMENT.md`).** The
   whole-page pass garbles dense body text + digits because each character gets too few pixels (input was
   ~3560px; scans are already clean high-contrast, so preprocessing is a non-lever). Fix: re-OCR each
   **paragraph** from a high-res neighbour-aware crop ("text_zoom"), then have the corrector **cross-vote**
   page-vs-zoom. An adversarial judge (63 blocks) showed blanket block-zoom is unsafe (wins paragraphs only,
   barely, and hallucinates on headings/titles — 49/63 blocks got a zoom-introduced error), so zoom is routed
   to paragraphs only and used as a *second opinion* the LM arbitrates, not a replacement. Recovers elevations
   the page got 0/3, plus استیلاء/قلمرو/قله/کهن; headings/titles/captions stay on the safe single-candidate path.

## Caveats
- Fast-moving space (GLM-OCR Feb 2026, DeepSeek-OCR 2 Jan 2026, mlx-vlm 0.6.3 Jun 2026) — re-verify at adoption.
- The central gap: **no candidate has published Persian CER** on degraded print with Persian digits + ZWNJ + dense
  RTL tables. Arabic benchmarks are the closest proxy and don't transfer guarantees.
- Refuted (do not rely on): official PaddleOCR-VL GGUF/Ollama tag (0-3); Qwen2.5-VL "49.2% CER on KITAB" (0-3).

## Open questions for the next bake-off
1. Persian CER of PaddleOCR-VL / DotsOCR (via deepseek-ocr.rs) on this book's pages vs qwen3-vl:32b-instruct?
2. Does a small Unsloth-style Persian fine-tune of a compact base reach competitive CER (fast specialist anchor)?
3. Post-OCR correction ranking of qwen3:32b vs gemma3:27b vs llama3.3:70b (recovery + hallucination scored)?
4. Wire Hezar CRAFT+CRNN into the gate's line-crop re-read as a Persian-native pixel cross-check?
