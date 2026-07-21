---
name: bazkhan
description: Restore a scanned Persian (Farsi) book PDF into a faithful side-by-side HTML viewer. Use when the user wants to OCR, restore, rebuild, or read a scanned Persian/Farsi book or PDF, mentions بازخوان/bazkhan, or asks to turn a Persian scan into clean HTML text.
---

# Bazkhan — restore a scanned Persian book

You are orchestrating **bazkhan**: a local-first pipeline (user's Ollama models do the bulk
reading) plus **Claude escalation** (you and your subagents re-read only the blocks the local
chain is unsure about). Raw OCR is never overwritten; every correction stays auditable.

Follow this flow exactly. Do not skip preflight, do not add extra questions, do not run
stages the flow doesn't name.

## 1. Input

The book is a PDF path (or a directory of page images). If the user didn't give one, ask
for it. Nothing else to configure — bazkhan runs one validated configuration (ADR-0004).

## 2. Preflight (hard gate — never soft-fail into a degraded mode)

Check, in order:

1. **CLI**: `bazkhan --help` works (try `uv run bazkhan --help` in a repo checkout). If not:
   `git clone https://github.com/pasmod/bazkhan && cd bazkhan && uv sync`, then use
   `uv run bazkhan …` (or `uv tool install .` for a global command).
2. **Ollama endpoint** reachable: `curl -s $OLLAMA_HOST/api/tags` (default
   `http://localhost:11434`). If not: tell the user to install/start Ollama
   (`brew install ollama && ollama serve`, or set `OLLAMA_HOST` to their server).
3. **Required models** present in `/api/tags` (~43 GB total):
   - `qwen3-vl:32b-instruct` (layout-OCR, zoom, gate) — `ollama pull qwen3-vl:32b-instruct`
   - `gemma3:27b` (corrector) — `ollama pull gemma3:27b`
   - `gemma4:e4b` (detect) — `ollama pull gemma4:e4b`

If anything is missing: **stop** and give the user exactly the fix commands above (ADR-0001).
There is no Claude-only fallback mode. The hardware floor is ~48 GB unified memory / an
equivalent GPU; if the models can't load, say so bluntly rather than trying smaller ones.

## 3. One question (AskUserQuestion)

Ask exactly one question — scope:

- **Sample — first ~10 PDF pages (recommended)**: judge quality, runtime and Claude-quota
  cost on a slice first. (~30–60 min local compute on an M-series Max; a handful of
  escalation subagents.)
- **Whole book**: state the honest cost — roughly 3–6 min of local compute per PDF page
  (a 300-page book is many hours, it runs unattended and resumes if interrupted), plus
  Claude escalation which consumes the user's subscription quota (typically a few hundred
  blocks for a full book).
- **Custom range**: ask for the A–B page range.

## 4. Run the local chain

```
bazkhan run "<INPUT>" --out <OUTDIR> --pages <A-B>
```

Default stages (already the CLI default): `render,segment,layout,zoom,correct,gate,detect,titlefix,build`.
Pick `<OUTDIR>` next to the input (e.g. `<bookname>_bazkhan`). The run prints per-page
progress; for long runs, run it in the background and report progress periodically.
All stages cache: a re-run (or an extended `--pages`) skips completed work.

## 5. Claude escalation (on by default — ADR-0002)

The local chain has flagged the blocks it is unsure about (amber/red gate verdicts,
suspect words, stylized titles/captions). Escalate them:

1. `bazkhan escalate prep <OUTDIR>` — writes `<OUTDIR>/escalate/crops/*.png` and
   ready-made subagent prompts `<OUTDIR>/escalate/batches/batch_NN.md`.
2. For each batch file: spawn one **general-purpose subagent with model `sonnet`** whose
   prompt is the batch file's content. Run batches concurrently. Each returns a JSON
   object mapping crop filename → transcription; save each to
   `<OUTDIR>/escalate/results_NN.json` exactly as returned.
   **Token ledger**: every subagent completion reports its token usage
   (`subagent_tokens`). Append one row per agent to
   `<OUTDIR>/escalate/token_ledger.tsv` — `id<TAB>model<TAB>crops<TAB>tokens` — the
   moment its notification arrives. Escalation is the book's only Claude spend; this
   ledger is how the user sees what a book actually costs.
   **Budget checkpoint (default 1,000,000 tokens; the user may set another figure)**:
   spawn batches in WAVES sized so one wave stays under the checkpoint (at the measured
   ~9k tokens/crop, ~8–10 batches of 12). When the ledger crosses the checkpoint: STOP
   spawning, merge what's done, rebuild the viewer, and report — tokens burnt, blocks
   done/remaining, projected total — then ask the user whether to continue. Batches are
   independent, so pausing loses nothing and the run resumes exactly where it stopped.
   Before the first wave, always show the projection (selected blocks × measured
   tokens/block) and get a go.
3. `bazkhan escalate merge <OUTDIR> <OUTDIR>/escalate/results_*.json --model claude-sonnet`
   — writes readings back as `ftext` (top display priority; raw text kept).
4. **Best-model pass** (you, the session model — the best available reader; cost-tiered,
   quality-guarded):
   - **Residue**: any crop whose Sonnet reading is empty or visibly garbled.
   - **All stylized crops** (manifest reason `stylized` — calligraphy, titles, ornate
     captions): re-read every one from the image. This is the class where a
     fluent-but-wrong reading is both most likely and undetectable from text alone.
   - **Spot-check**: ~8 random non-stylized crops (or all, if fewer). Compare your reading
     to Sonnet's; a material discrepancy = wrong/missing WORDS, not spacing or ي/ی glyph
     variants. If more than 1 of 8 is materially wrong, widen the re-read to all
     gate-red + suspect crops before finishing.
   Read with the same rules as the batch prompt. For a large run, do this pass as one or
   more **subagents with the session's own model** (prompt = crop list + Sonnet's readings
   + the batch rules, returning only material corrections) so its burn lands in the token
   ledger too; for a small sample, inline reading is fine (ledger row `verify-inline` with
   tokens marked `~`). Save the corrections to `results_best.json` and merge with
   `--model` set to your own model name — a later merge overrides Sonnet's ftext for
   those blocks.
5. Rebuild the viewer: `bazkhan run "<INPUT>" --out <OUTDIR> --stage build`

Escalation quality context (validated 2026-07-21): Sonnet ≈0.75 word-level agreement with
the best reference on hard blocks, local chain ≈0.18, Haiku ≈0.08 (never use Haiku-tier).

## 6. Deliver

1. Open `<OUTDIR>/viewer.html` in the browser.
2. One-paragraph summary: pages processed, total blocks, how many were escalated (the
   prep step printed the count and reasons), the spot-check result (e.g. "spot-check:
   0/8 material discrepancies"), and the token bill from the ledger — total by model
   tier, per escalated block, per page. Output path.
3. Mention the viewer controls briefly: corrections toggle (green/amber/red), raw-OCR
   toggle, click a dotted word to pick among candidate readings, wheel = synchronized zoom.

## 7. After a sample

Offer to continue with the whole book: same command with `--pages 1-<N>`; completed pages
are cached and skipped, then escalate the new flags and rebuild. Remind the user of the
honest whole-book runtime and quota cost before starting.
