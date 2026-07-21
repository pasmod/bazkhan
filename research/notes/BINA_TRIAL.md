> **Raw lab notes.** Written during development of [bazkhan](https://github.com/pasmod/bazkhan)
> on its demo book (راهنمای تاریخ شاهنشاهی ایران, 1967). Kept as-is for the record —
> see research/FINDINGS.md for the polished synthesis. File paths refer to the private
> research workspace and may not exist in this repo.

# Bina-0.1 trial — REVISED verdict: works when driven on-contract; promising, needs GGUF for adoption

Trialed **[Reza2kn/Bina-0.1](https://huggingface.co/Reza2kn/Bina-0.1)** — a community fine-tune of
`datalab-to/surya-ocr-2` (the same base shipped as `bookpipe.py --engine surya`) marketed as **بینا ۰.۱** on
PersianVLM.com, "Persian-specialized" OCR. Uploaded 2026-07-20, openrail license, 0.7B params bf16 merged
safetensors (full model, not adapter-only). Two rounds: a first round that produced a wrong "broken release"
verdict, and a second round that identified the real cause and flipped it. Keeping both because the failure
mode is a general lesson for trialing task-specialist OCR models.

## Round 1 (WRONG verdict, kept as a lesson): generic harness prompt → looping garbage
Ran through `scripts/hf_ocr_trial.py` unmodified (generic "return clean Markdown" prompt, 4096px input) in an
isolated venv (`transformers==5.14.1` + torchvision — the model is the new **Qwen3.5** architecture, unsupported
by our pinned 4.57.6, and the repo ships no `trust_remote_code` fallback). Result: 3/5 pages degenerated into
verbatim repetition loops to the token cap; anti-repetition decoding (`repetition_penalty=1.3`,
`no_repeat_ngram_size=4`) made it *worse* — fabricated content, Cyrillic glyphs mid-word, and the same fake email
address verbatim on two unrelated pages. Round-1 outputs kept as `eval/hf_ocr/Reza2kn_Bina-0.1/{id}.txt` +
`{id}.repcheck.txt`.

Two misdiagnoses along the way, both worth remembering:
- The scary load-time warning `eos_token_id (248044) out of vocab range` is a **red herring** — the base
  `datalab-to/surya-ocr-2` ships byte-identical config values and works fine in production. The real stop token
  (`<|im_end|>` = id 2) is correctly wired in `generation_config.json`.
- The loops were NOT a broken release. They were **our prompt driving the model off its training distribution**.
  `surya/inference/prompts.py` says it outright: *"The exact wording is the model's training-time contract — do
  not paraphrase without retraining."* A task-specialist fine-tune has no instruction-following slack left; asked
  for Markdown it has never produced, it can neither comply nor stop. (This also explains why the earlier
  direct-HF trial of the *base* surya-ocr-2 via this harness produced an empty dir — same off-contract prompt.)

## Round 2 (correct): Surya's native contract → 4/5 pages good, structured output
Replicated the surya CLI's full-page path exactly: prompt `"OCR this image to HTML. Each block is a div with
data-label and data-bbox (x0 y0 x1 y1, normalized 0-1000)."` + `scale_to_fit` to the ≤3072×2048 grid-snapped
budget. Greedy decoding, no repetition hacks. Outputs: `{id}.native.txt`.

| Page | Round 1 (generic prompt) | Round 2 (native contract) |
|---|---|---|
| 0005l (dense TOC — hardest layout) | 100% degenerate loop | ✅ structured two-column `عنوان/صفحه` table + map/photo lists, plausible page numbers; terminated naturally in 52s |
| 0016r (body prose) | good first pass, then duplicated itself | ✅ clean labeled blocks; all critical digits correct (۵۶۷۱، ۱۰۵۰، ۱۲۰۰، ۶۰۰); Image+Caption blocks placed |
| 0032r (prose + margin year column) | looped `نوع/شعار/قم` ×350 | ✅ full prose + the *real* marginal BC-year column (۵۱۳…۵۰۱) as individual Page-Footer divs — what looked like looping was the model unable to express a genuinely repetitive page structure outside its native format |
| 0050l (prose + footnotes + year margin) | looped fake `۲۰۰۱` ×270 | ✅ near-perfect: correct dates (۳۲۸/۳۲۷/۳۲۶/۳۲۵/۳۲۳ ق م), Latin footnotes `Statira / Selocuse / Antigone`, year margin as a bounded table |
| 0001r (stylized calligraphy cover) | 24 chars garbled | ❌ still loops on the calligraphy (`بناسبت تا جذاری فرخنده…` repeated) — the project's known wall; no local model reads this page |

Quality vs the anchor on shared pages: **competitive, different error mix** — e.g. on 0016r Bina reads کرمان's
elevation as ۱۶۰۰ (qwen: ۱۳۰۰) but garbles the heading `دریاچه‌های ایران`→`ورید پای ایران` (qwen correct) and
`کرکس`→`گرانس` (qwen correct). Structure/labels/bboxes are Surya-native and map straight onto the existing
`SURYA_LABELMAP` adapter. Not a clear win over the base surya engine from 5 pages — needs the same A/B the base
got (full-book run, TOC/index + body sampling) before any adoption call.

## Adoption path (concrete, not yet done)
- Transformers-on-MPS is NOT the production route: 49–487s/page (no fused linear-attention kernels on Metal:
  `flash-linear-attention`/`causal-conv1d` are CUDA-only) vs ~21s/page for the base via llama.cpp.
- The right route is the existing one: **convert Bina's merged safetensors to GGUF** (llama.cpp already runs this
  exact architecture — the base's `surya-2.gguf` is the proof, cached locally) and point the surya CLI at it via
  `SURYA_GGUF_LOCAL_MODEL_PATH` / `SURYA_GGUF_LOCAL_MMPROJ_PATH` (env-based settings in `surya/settings.py`).
  Then `bookpipe.py --engine surya` picks it up with zero code changes. Needs llama.cpp's `convert_hf_to_gguf.py`
  (repo script, not in the brew binaries) + an mmproj extraction; verify the script's qwen3_5 support first.
- Cover/calligraphy pages will still loop → keep a token cap + rely on surya's existing parse-fallback
  (full-page parse failure falls back to layout + per-block OCR in `RecognitionPredictor`).

## Verdict (revised)
- **The model is NOT broken — our harness was.** Driven on its training contract it produces well-structured,
  competitive Persian OCR on 4/5 standard test pages, including the dense-TOC page.
- **Do not adopt yet**, but for a different reason than round 1: no GGUF exists (transformers/MPS is 10–20×
  too slow for the 310-page book), and 5 pages is not an adoption benchmark. Next step if pursued: GGUF-convert,
  then re-run the surya-vs-bina A/B on the full `book_full` range via the unchanged `--engine surya` pipeline.
- **Generalizable lesson for `hf_ocr_trial.py`:** the generic Markdown prompt is only valid for
  instruction-tuned generalist VLMs. For task-specialist models (surya family, and likely others), find and use
  the exact training-time prompt + preprocessing, or the trial measures the harness, not the model.
