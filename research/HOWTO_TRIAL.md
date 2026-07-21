# Trial a new OCR model on your book in ~10 minutes

New OCR/VLM models appear monthly. Before proposing one as a bazkhan engine, run it on
*your actual pages* — every model in [FINDINGS.md](FINDINGS.md)'s graveyard looked good
on a leaderboard first.

## 1. Get comparison pages

Run the normal chain on a few representative pages first (a dense TOC/index page, a plain
body page, a page with figures/captions, the title page):

```bash
bazkhan run "book.pdf" --out trial_book --pages 1-10
```

`trial_book/units/*.png` are the 4096px page images every engine should be fed
(resolution matters: 3000px is measurably worse, ~5300px makes models loop), and
`trial_book/layout/*.json` is the anchor's reading to compare against.

## 2. Run the candidate

- **Ollama model**: `bazkhan run … --model <tag> --out trial_candidate --stage layout,build`
  (never a bare thinking-model tag — use `-instruct` variants; thinking models return
  empty output on dense pages).
- **Hugging Face / MLX model**: use [`hf_ocr_trial.py`](hf_ocr_trial.py):
  ```bash
  python3 hf_ocr_trial.py <org/model> --ids 0001r,0005l,0016r --out trial_hf
  ```
  **Caveat that invalidated one of our own trials:** the generic Markdown prompt in this
  harness is only valid for instruction-tuned generalists. A task-specialist model
  (Surya-family, layout-specialists) must be driven with its *training-time* prompt and
  preprocessing — check the model's own inference code first, or you'll conclude a
  working model is broken.

## 3. Score it, don't eyeball it

Check, in this order — these are the failure modes that actually discriminate:

1. **Digits**: pick a page with printed numbers (dates, elevations). Are they exact?
   (Chandra corrupted ۵۶۷۱→۹۷۱۰; several Persian fine-tunes drop digits on *clean* crops.)
2. **Dense dotted-leader tables**: does it read every row, or loop/flatten?
3. **Proper nouns**: royal names, dynasties — count correct vs garbled against the scan.
4. **Degenerate behavior**: repetition loops, prompt echo, foreign-script injection.
5. **Whole-page coverage**: does it read the full page or silently truncate?

For transcription-level comparison against a reference reading, use
[`score_readings.py`](score_readings.py) (word-level agreement after Persian
normalization):

```bash
python3 score_readings.py manifest.json candidate.json --ref-field ftext
```

where `manifest.json` follows the escalation-prep format (`bazkhan escalate prep` emits
it) with a reference field added by the best reader you have.

## 4. Adoption bar

A candidate replaces or joins an engine only if it **beats the anchor on your book's
hard content** (tables/index/names) **without regressing body text or digits**, across
at least ~10 diverse pages — and the result is written up (numbers, examples, verdict)
in a note under [`notes/`](notes/). Ties don't ship.
