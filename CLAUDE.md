# CLAUDE.md — bazkhan contributor guide

Read this first in any session working on bazkhan. Vocabulary: [`CONTEXT.md`](CONTEXT.md).
Locked decisions: [`docs/adr/`](docs/adr/). Model/method evidence: [`research/FINDINGS.md`](research/FINDINGS.md).

## What this is

`bazkhan` restores a scanned Persian book into a self-contained side-by-side HTML viewer.
Local chain (user's Ollama): `render → segment → layout → zoom → correct → gate → detect →
titlefix → build`. Claude escalation (the skill session) re-reads only flagged blocks →
`ftext`: Sonnet-tier batches for the bulk, then a best-model VERIFY pass (all stylized
crops + ~8-crop random spot-check, widen on failure — see ADR-0002 amendment). One
validated configuration, no small-model path (ADR-0004); mandatory Ollama endpoint, no
Claude-only fallback (ADR-0001); hybrid local+Claude is the product (ADR-0002).

## Layout

```
src/bazkhan/
  cli.py        bazkhan run / bazkhan escalate {prep,merge}
  textnorm.py   fa_norm/declean/norm/fix_punct + regex classes (pure)
  ollama.py     OLLAMA_HOST endpoint, _ollama_text, _parse_arr/_parse_obj
  pdf.py segment.py ocr.py zoom.py table.py calligraphy.py correct.py
  gate.py       pixel gate + digit-gate + _clear_pixel_meta
  detect.py dedup.py titlefix.py escalate.py
  viewer/       build.py + templates/(viewer.{html,css,js}) + fonts/*.woff2 (Vazirmatn, OFL)
skill/SKILL.md  the Claude Code skill (preflight → one question → run → escalate → deliver)
tests/          unit + mocked-stage tests (no Ollama); test_golden.py replays the cassette
research/       FINDINGS.md (polished) + notes/ (raw lab reports) + trial tools
demo/           source book PDF + sample viewer
```

## Invariants (do not break)

- **Raw `text` is never overwritten.** Corrections go to `ctext`, escalation to `ftext`;
  display priority ftext > ctext > text. Every mutation stage stores provenance
  (`_correct_mode`, `_ftext_model`, …) and reversible originals (`_otype`, `_obbox_clamp`,
  `_suppress`, `obbox`).
- **LLM = judge/selector, never free-text author** on degraded print. Correctors are
  guardrailed (digit-lock, Latin-guard, foreign-script guard, abstain-on-unreadable);
  `detect` only flags words present VERBATIM; auto-applying "obvious" fixes is how
  fluent-but-wrong Persian gets in.
- **Stage caching**: every stage skips work already on disk; `--stage build` must always
  be able to rebuild the viewer from cached JSONs.
- Ollama request-body **dict key order is part of the golden-test contract** (the cassette
  keys are body hashes) — don't reorder fields in `_ollama_*` helpers casually.

## Gotchas (measured the hard way — do not relearn)

1. **Thinking models emit EMPTY output.** qwen3*/gemma4* default to a hidden `thinking`
   field → empty `response` on dense pages. Use `-instruct` VL tags for OCR; set
   `think: false` (and `/no_think` for `qwen3:*` text calls). `gemma3:*` does not think.
2. **Render resolution**: feed VLMs 4096px long-edge. 3000px is less accurate; 5316px
   makes models loop. `PIL.Image.MAX_IMAGE_PIXELS = None` required (cover scans are huge).
3. **RTL punctuation**: OCR emits spaced punctuation (` ، ` ` « » `); under bidi these
   neutral marks float to the wrong side. Fixed at render time (`fix_punct`), never in the
   stored JSON.
4. **Arabic glyphs**: models emit ي/ك/ى and Arabic-Indic digits ٠-٩; normalize to Persian
   ی/ک/ی and ۰-۹ at render (`fa_norm` inside `fix_punct`). Stored OCR stays byte-faithful.
5. **Scanned-book PDFs wrap a landscape scan in a portrait page** → `get_pixmap`
   distorts; always try extracting the embedded image first (`pdf.render_pdf` does).
6. **Specialist OCR models** (dots.ocr, PaddleOCR-VL, DeepSeek-OCR) were tried and
   rejected on degraded Persian — see `research/FINDINGS.md` before re-proposing one.
   Model swaps must be re-benchmarked on Persian (digits, ZWNJ, dense RTL tables), not
   adopted from general/Arabic leaderboards.

## Dev loop

```bash
uv sync
uv run pytest              # unit + mocked stage tests, no Ollama needed
uv run ruff check src tests
uv run bazkhan run demo/*.pdf --out /tmp/book --pages 1-3   # needs Ollama + models
```

`tests/test_golden.py` replays the recorded model-call cassette over the fixture PDF and
compares stage outputs; it auto-skips if the fixture assets are absent. When a change
*intentionally* alters output (e.g. viewer CSS), re-record the golden hashes and say so
in the commit message.
