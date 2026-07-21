# bazkhan (بازخوان)

[![CI](https://github.com/pasmod/bazkhan/actions/workflows/ci.yml/badge.svg)](https://github.com/pasmod/bazkhan/actions/workflows/ci.yml)

**Turn a scanned Persian book into a clean, readable HTML book — on your own machine.**

You give bazkhan a PDF of an old scanned Farsi book. It rebuilds every page as real,
selectable Persian text, laid out exactly like the original — same positions, same
figures (cropped from the scan itself), same aspect ratio — side by side with the
original scan, with synchronized zoom. The result is one self-contained `viewer.html`
that works offline.

بازخوان means "the re-reader".

**[Browse the live demo →](https://pasmod.github.io/bazkhan/)** — a restored 1967 Persian
history book, راهنمای تاریخ شاهنشاهی ایران.

## How it works

Local models (via [Ollama](https://ollama.com)) do the heavy reading: page layout, OCR,
a zoomed second-opinion pass, a correction pass, a pixel-verification pass, and an
error-detection pass. Then, for the blocks the local chain is *unsure* about — degraded
print, stylized titles, disputed words — the **bazkhan Claude Code skill** escalates just
those crops to Claude, which reads them far better than any local model we measured.

Honest labels everywhere: raw OCR is never overwritten. Corrections are highlighted,
pixel-verified corrections are green, uncertain ones amber, and genuinely ambiguous words
become click-to-choose candidates in the viewer.

## Hardware requirements — read this first

**This will not work on smaller machines.** The validated chain runs
`qwen3-vl:32b-instruct` + `gemma3:27b` (~43 GB of model weights) and needs:

- **≥ 48 GB unified memory** (Apple Silicon) or an equivalent GPU setup
- ~50 GB free disk for models
- macOS or Linux with [Ollama](https://ollama.com) installed

There is deliberately **no small-model mode**: on degraded Persian print, small models
were measured to fail badly, and we won't ship a quality level we haven't validated.
If your machine is below the floor, bazkhan is not for you (yet).

## Install

```bash
# 1. Ollama + models (~43 GB, one-time)
brew install ollama          # or https://ollama.com/download
ollama pull qwen3-vl:32b-instruct
ollama pull gemma3:27b
ollama pull gemma4:e4b

# 2. bazkhan
git clone https://github.com/pasmod/bazkhan && cd bazkhan && uv sync
# then either `uv run bazkhan …` from the checkout, or `uv tool install .` for a global command
```

## Use it as a Claude Code skill (recommended)

Copy `skill/SKILL.md` into `~/.claude/skills/bazkhan/SKILL.md`, then in Claude Code:

> restore this book: ~/scans/my-persian-book.pdf

The skill checks your setup, asks one question (sample first, or the whole book), runs
the local chain, escalates the hard blocks to Claude, and opens the finished viewer.
Escalation uses your Claude subscription; the sample mode exists so you can judge
quality, runtime, and quota cost on ~10 pages before committing to a whole book.

## Or run just the local chain from the CLI

```bash
bazkhan run "کتاب.pdf" --out book_out --pages 1-10
open book_out/viewer.html
```

No Claude account needed for this — you get the full local-chain quality without the
escalation polish. All stages cache and resume: re-run with a bigger `--pages` and only
new pages are processed.

## What the viewer gives you

- Each page reconstructed at the scan's true aspect ratio, blocks in their printed
  positions, figures cropped from the scan and embedded
- Original scan side by side, synchronized wheel-zoom, double-click to zoom a region
- **corrections** toggle: green = pixel-confirmed, amber = uncertain, red = pixels back
  the raw reading; hover shows the original OCR
- **raw** toggle: the untouched OCR text
- Dotted low-confidence words: click to pick among up to 3 candidate readings
- Works fully offline; fonts bundled ([Vazirmatn](https://github.com/rastikerdar/vazirmatn),
  OFL). Want a different Persian font? Drop your own `.woff2` files into the output's
  `fonts/` folder (keep the filenames) — see the FAQ.

## FAQ

**Why is there no Docker image?**
The compute lives in your host Ollama, and Apple-Silicon GPUs (Metal) have no container
path — a Docker image would either be empty glue or slow. `pyproject.toml` + `uv` is the
whole environment.

**Why exactly these models?**
They won task-specific bake-offs on degraded Persian print — see
[`research/FINDINGS.md`](research/FINDINGS.md) for what we tried and the numbers.
`--engine surya` (surya-ocr-2) is a documented alternative that beat the default on dense
TOC/index tables; `--model` lets experimenters swap models, unsupported.

**Can it run fully offline / without Claude?**
The local chain, yes (see the CLI section). The escalation stage needs Claude and is what
lifts the hardest blocks from ~0.18 to ~0.75 agreement with the best reference reading.

**Other languages?**
Built and validated for Persian. `--lang`/`--ltr` exist, but nothing outside Persian has
been validated — treat it as an experiment.

**Where does the demo book come from?**
راهنمای تاریخ شاهنشاهی ایران (1967). It ships with the repo as the test corpus and demo
(historical document; no license claimed on the book content — see
[`docs/adr/0003`](docs/adr/0003-publish-source-book-and-results.md)).

**How do I use my own font in the viewer?**
Replace the `.woff2` files in `<out>/fonts/` with your font's files under the same names,
or edit the `@font-face` rules at the top of `viewer.html`. (The build copies whatever
`.woff2` files live in `src/bazkhan/viewer/fonts/`, so a source-checkout swap also works.)

## License

Code: [MIT](LICENSE). Bundled Vazirmatn font: SIL OFL 1.1 (its license file ships next to
the fonts). Demo book content: historical document, no license claimed.
