> **Raw lab notes.** Written during development of [bazkhan](https://github.com/pasmod/bazkhan)
> on its demo book (راهنمای تاریخ شاهنشاهی ایران, 1967). Kept as-is for the record —
> see research/FINDINGS.md for the polished synthesis. File paths refer to the private
> research workspace and may not exist in this repo.

# Render audit — page-by-page generalizable viewer fixes

Goal: go through the reconstruction viewer **page by page** and fix rendering/layout defects with
**generalizable** code changes (renderer / CSS / build-time structural pre-passes), never per-page hacks
and never mutating stored OCR text. All fixes live in `scripts/bookpipe.py` (`block_html`, `VIEWER_CSS`,
`VIEWER_JS`, and three new build-time pre-passes) and the viewer it generates.

## Method

1. **Audit (74 agents, one per unique page).** The 118-page `book_full` run has 44 near-duplicate scans;
   the 74 **non-dup** pages were each audited by a sub-agent that read the page's `layout/<id>.json` +
   the content-cropped scan `view/<id>.png`, was given the exact rendering contract (how `block_html`
   positions each block, the table renderer's 2-column `title|page` assumption, `fitBlock`'s font search,
   `fa_norm`/`fix_punct`/`normalize_margins`), and reported only **code-fixable** defects (not one-off OCR
   word garbles). Each defect: `{category, severity, generalizable, block_idx, evidence, proposed_fix}`.
2. **Synthesize.** Defects were deterministically tallied by category, then a lead-engineer agent (after
   reading the renderer) turned the clusters into concrete, ranked, audit-safe code changes.

Defect distribution (generalizable only): `font_fit` 32 / `multicol_table` 20 / `type_mislabel` 21 /
`block_overlap` 11 / `caption_assoc` 8 / `footnote_style` 9 / `figure_crop` 5 / others. Blank pages
(`0003r,0004,0012,0014r,0015r`) confirmed correctly blank.

## The 8 fixes (all shipped, all reversible)

Every fix keeps an audit trail and never rewrites OCR `text`: type relabels store `_otype`, render-skips
set `_suppress`, geometry clamps store `_obbox_clamp`. All are book-agnostic (no per-page/per-book data).

| # | Fix | Root cause | Location |
|---|---|---|---|
| 1 | **TOC: require a real digit in the page cell; skip `---` and `عنوان\|صفحه` rows** | `NUM` matched dash-only `---`, so markdown separators rendered as fake rows and repeated headers printed as inline garbage | `block_html` table branch (both the `halves` loop and the fallback); new module `NUM_PAGE` |
| 2 | **Add a `footnote` type + `.t-footnote` CSS + deterministic reclassifier** | no footnote type/style existed → bottom-of-page numbered refs rendered as centered captions or collapsed tables | `layout_prompt` enum, `SURYA_LABELMAP` (`Footnote→footnote`), `VIEWER_CSS`, `reclassify_blocks` |
| 3 | **`fitBlock` 9px prose floor; overflow downward instead of clipping to 3px** | binary search `lo=3` + `overflow:hidden` shrank under-sized prose bboxes to unreadable | `VIEWER_JS fitBlock` |
| 4 | **Render tall-narrow blocks vertically (`writing-mode:vertical-rl`)** | map/margin labels are portrait bboxes; horizontal layout collapsed them to ~3px | `block_html` (`vlabel` class), `VIEWER_CSS` |
| 5 | **Clamp small (<25‰) vertical overlaps at build time** | VLM over-sizes heading bboxes → absolutely-positioned blocks collide | `clamp_overlaps` (before `normalize_margins`) |
| 6 | **Suppress text blocks >70% inside a figure bbox** | labels baked into the figure crop were also rendered as text → double-print | `mark_suppress`; `block_html` early-return on `_suppress` |
| 7 | **Drop thin-strip "figures" (min dim <50‰ AND aspect >5:1)** | column rules / borders mistyped as figures → meaningless dark bars | `mark_suppress` (figure branch) |
| 8 | **Don't mute a mid-page 4-digit year as a running folio** | `.t-page_number` muted/centered the title-page publication year (`۱۳۴۵`) | `reclassify_blocks` (year → paragraph) |

`normalize_margins` now excludes `_suppress` blocks from the content frame, so suppressed strips/labels
don't distort uniform margins. Fixes 1–2 also went into the pipeline **schema** (prompt enum + Surya map),
so future books get `footnote` typed at OCR time, not only patched at build.

## Viewer: hash deep-linking

`build_viewer` now stamps each page with `data-id`; `VIEWER_JS` reads `location.hash` on load + `hashchange`,
so `viewer.html#<page-id>` (e.g. `#0026r`) opens directly on that page. Generalizes to any book.

## Verification

Rebuilt `book_full` and checked via the `book-full` preview (`:8767`):
- Spot-checked one page per fix category (5r/7l TOC, 26r footnote+vertical labels, 11l year+title, 7l
  figure-label suppression, errata 9r unchanged): all render correctly, titlefix highlight intact.
- **Full 118-page sweep:** no page that had content now renders empty (suppression is targeted: 23 blocks),
  no `vlabel` mis-trigger (12 total, ≤2/page), 22 overlaps clamped, **0 sub-8px prose blocks**, no console errors.

## Remaining (NOT render-fixable)

- **Missed-content pages** `0002l, 0014l, 0032l, 0040l, 0041l`: the `layout` stage under-captured real
  content — needs re-running layout (higher-res or `--engine surya`), not a renderer change.

## Cross-ref: the hybrid table-splice (resolved net-negative on pp.1–60)

Investigating the "current model version made layout worse" report (it was `--engine surya`): on the 118-page
A/B, **Surya degrades layout structure** (0 `title`/`footnote` blocks, −26% figures, −28% page numbers,
over-fragmented paragraphs) while only its **table TEXT** is sometimes better. `scripts/hybrid_merge.py`
splices Surya table text into qwen's structural base, but a structure guard (`adopt Surya only if it
extracts strictly more `title|page` rows`) yields **0 splices on pages 1–60** — Surya's table text is a
mixed bag here (fixes `بشقاب نقره از دوره ساسانیان`, breaks `هرمز→عرمز`) and qwen extracts ≥ rows on every
table; it also flattens multi-column errata tables to prose. **Conclusion:** qwen `book_full` is the best
artifact for this range; Surya's table win is real only on the alphabetical back-index (pp. ~200+, not yet
OCR'd). `book_hybrid/` is therefore currently byte-identical to `book_full` and redundant. The guarded
merge script is kept for when the book is extended past the back-index.
