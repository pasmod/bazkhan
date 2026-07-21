# Ubiquitous Language — Bazkhan (بازخوان)

Glossary of the terms this project uses. Vocabulary only — no implementation details.

| Term | Meaning |
|---|---|
| **Bazkhan** | The product: a Claude Code skill + pipeline that restores a scanned Persian book into a faithful side-by-side HTML viewer. Persian بازخوان, "the re-reader". |
| **Demo Book** | The published sample corpus and its restored result: راهنمای تاریخ شاهنشاهی ایران (1967), shipped with the repo and browsable as a live demo. |
| **Book** | A scanned Persian (Farsi) book supplied by the user as a PDF (or directory of page images). |
| **Spread** | One PDF page containing *two* facing book pages side by side (right page first in RTL reading order). Detected automatically; portrait pages count as a single page. |
| **Book Page** | One physical page of the book after spread splitting. The unit of processing and display. |
| **Block** | One layout region on a book page (paragraph, heading, title, table, figure, caption, footnote, page number) with its position (bbox) and recognized text. |
| **Local Chain** | The sequence of stages run entirely on the user's machine via their Ollama endpoint: render → segment → layout-OCR → zoom → correct → gate → detect → titlefix → build. |
| **Raw Text** | A block's text exactly as the layout-OCR model read it. Never overwritten by later stages. |
| **Correction** | A corrector model's proposed improvement of a block's raw text. Stored alongside the raw text, shown highlighted, always reversible. |
| **Gate Verdict** | The pixel re-read's judgment of a correction: confirmed (green), uncertain (amber), or pixels-back-raw (red). |
| **Suspect Word** | A word all OCR passes agree on but that the detect stage flags as not fitting its sentence — a soft review hint, never auto-fixed. |
| **Escalation** | Re-reading the blocks the local chain is unsure about (amber/red gate, suspect words, stylized types) with Claude inside the skill session. Produces the Escalated Text. On by default. |
| **Verify Pass** | After the Sonnet-tier batch reads, the session's best model re-reads every stylized crop and spot-checks a small random sample of the rest (widening if the sample fails). Its corrections override as a later ftext layer. Catches filename↔text mismaps and fluent-but-wrong names that text-level review cannot see. |
| **Escalated Text** (`ftext`) | Claude's reading of an escalated block. Displayed with top priority (escalated > corrected > raw); raw text is still kept. |
| **Sample Mode** | Processing only a small page range first so the user can judge quality, runtime, and Claude-quota cost before committing to the whole book. |
| **Viewer** | The self-contained offline HTML output: each book page reconstructed at true aspect ratio, side by side with the original scan, synchronized zoom. |
| **Ollama Endpoint** | The user-configured URL of their Ollama server that hosts the local models. Mandatory; the skill fails cleanly without it. |
