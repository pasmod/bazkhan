> **Raw lab notes.** Written during development of [bazkhan](https://github.com/pasmod/bazkhan)
> on its demo book (راهنمای تاریخ شاهنشاهی ایران, 1967). Kept as-is for the record —
> see research/FINDINGS.md for the polished synthesis. File paths refer to the private
> research workspace and may not exist in this repo.

# PaddleOCR-VL trial via deepseek-ocr.rs — result (NOT adoptable for Persian)

Trialed the Rust/Candle/Metal engine **[deepseek-ocr.rs](https://github.com/TimmyOVO/deepseek-ocr.rs)** with
**PaddleOCR-VL** (the repo's recommended doc/table model) on this book's dense Persian TOC/index pages, to see
if it beats `qwen3-vl:32b-instruct` as a table parser (next-steps #4).

## Build & engine: ✅ works on Apple Silicon
- Fixed a Homebrew `cargo` dyld break first (`libgit2`→`libllhttp.9.3` missing; symlinked 9.4.1→9.3).
- `cargo build -p deepseek-ocr-cli --release --features metal,accelerate` → built in **2m27s**.
- PaddleOCR-VL weights auto-download `PaddlePaddle/PaddleOCR-VL` (~1.9 GB safetensors) to
  `~/Library/Caches/deepseek-ocr/`. Loads on Metal in **224 ms**, **280 tok/s** prefill, **47 tok/s** decode.
  The engine is solid and fast. (CPU path errors on f16: "accelerate backend does not support f16 matmul" — use
  `--device metal`.)

## Model on Persian: ❌ unusable (degenerate / empty)
Canonical prompt `<image>OCR:` (from the repo's benchsuite), `--device metal --dtype f16`.

| Page | Input | Result |
|---|---|---|
| 005r (dense TOC) | 2200px, crop on, base 1024 | **degenerate repetition** — `معناول`, then `-15 -12 … -1 -1 -2 -11 …` (172 tokens of junk) |
| 005r (dense TOC) | 4096px, crop on | **hung** (>5 min, no output) — pathological tile count |
| 005r / 013r | 2200px, base 1600/image 1024 | **empty** output |
| 013r (clean prose) | 2200px, base 1600 | **empty** output |

PaddleOCR-VL fails on this degraded Persian print at every setting tried — both dense tables and clean prose.
This matches the DeepSeek-OCR-family Persian weakness (DeepSeek-OCR base ~149% CER, `MODEL_RESEARCH.md` #3): the
family is trained on CJK/Latin docs and degenerates on Perso-Arabic.

## Anchor on the same page (005r): ✅
`qwen3-vl:32b-instruct` returns a faithful structured table:
`عنوان | صفحه` → `مختصری درباره وضع جغرافیایی ایران | ۱` · `آغاز تاریخ ایران | ۵` · `حکومت مادیها | ۱۴` …
i.e. near-correct cells + page numbers. Estimated CER: anchor ≪ PaddleOCR-VL (which is ~100%+, degenerate).

## Verdict
- **Do NOT adopt PaddleOCR-VL** as a table parser. It loses decisively to the anchor on Persian. Keep
  `qwen3-vl:32b-instruct` for layout + tables.
- **DotsOCR deprioritized (not run):** the repo's *recommended* doc/table model (PaddleOCR-VL) already failed
  catastrophically; DotsOCR is a DotsVision + **Qwen2** VLM (older lineage than our **Qwen3-VL** anchor) and needs
  a ~9 GB download + 30–50 GB activations on high-res pages with slow vision prefill. Low expected payoff vs cost.
  The engine is built and cached, so DotsOCR can be trialed on request (`--model dots-ocr --dtype bf16`).
- **Re-check at adoption time** — the engine is good; if a Persian-tuned weight ships for it, revisit. The bottleneck
  is the model's Persian coverage, not the runtime.
