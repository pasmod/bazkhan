> **Raw lab notes.** Written during development of [bazkhan](https://github.com/pasmod/bazkhan)
> on its demo book (راهنمای تاریخ شاهنشاهی ایران, 1967). Kept as-is for the record —
> see research/FINDINGS.md for the polished synthesis. File paths refer to the private
> research workspace and may not exist in this repo.

# Confidence-gate PoC — zoomed local-VLM re-read of changed spans (page 16)

**Idea:** after the local corrector edits a word, re-read a **2× zoomed crop** of that line from the original scan with a local VLM (`qwen3-vl:32b-instruct`). Accept the edit only if the higher-resolution re-read agrees with the pixels. Fully local. This attacks the universal failure mode (confident fluent-but-wrong "fixes").

**Method:** crop the text column of `pages/p-016.png` (right page of the spread), segment lines by horizontal ink-projection (numpy), upscale each line-band 2×, re-read with the VLM. Compared the zoom re-read to the original 4096px OCR (`out/qwen3-vl_32b-instruct/p-016`).

**Result — the zoom re-read recovers errors the full-page pass missed, and enforces faithfulness:**

| word / span | raw 4096px OCR | zoomed line re-read | verdict |
|---|---|---|---|
| Baluchestan mountain | `نفتان` ✗ | **`تفتان`** ✓ | gate ACCEPTS fix (pixels confirm) |
| "from sea level" | `دارا` ✗ | **`دریا`** ✓ | ACCEPT |
| Mashhad | `بشهد` ✗ | **`مشهد`** ✓ | ACCEPT |
| "ancient sea remnant" | `نهین` ✗ | **`کهن`** ✓ | ACCEPT |
| water salinity | `پساب شور` ✗ | **`بسیار شور`** ✓ | ACCEPT |
| "lower/پست" | `بسته‌تر` ✗ | **`پست‌تر`** ✓ | ACCEPT |
| Urmia navigability | `قابل کشتیرانی` | `قابل کشتیرانی` (NO `نیست`) | gate REJECTS any knowledge-based `نیست` insertion → stays faithful to the print |
| elevations (Kerman/Mashhad/Tabriz) | `۱۲۰ / ۱۰۵ / ۱۳۰۰` | `۱۳۰۰ / ۱۰۵۰ / ۱۲۰۰` | DISAGREE → flag digits for human (zoom likely more correct) |
| Natanz mountain `کرکس` | `کرکس` (loc garbled) | `ذرّتس` ✗ (zoom garbled it) | DISAGREE + both weak → flag for human |

**Conclusions:**
- The gate **adds real accuracy**: the 2× zoom re-read fixed ~6 words the 4096px pass got wrong on a single page (تفتان, مشهد, دریا, کهن, بسیار شور, پست) — confirming "re-read the crop bigger" is a genuine lever, not just a check.
- The gate **enforces faithfulness over world-knowledge**: it would reject a corrector's `نیست` insertion (Urmia *is* non-navigable in reality, but the gate keeps what the page prints) — exactly the over-correction class to suppress in an archive.
- The gate is **not infallible**: zoom occasionally garbles too (`کرکس`→`ذرّتس`). Rule: auto-accept only when the zoom re-read agrees with the corrector's edit; when they disagree AND both look weak, **flag for human** — that residual set is the irreducible human-in-the-loop minimum.

**To harden for production:** (1) line→token alignment so edits are gated at word granularity, not whole-line; (2) robustness on the VLM call (one line hit a transient HTTP 400; retry/backoff); (3) line segmentation generalised to multi-column/TOC pages (here it worked because the text was a single right-hand column).
