"""Stage — detect: flag words every OCR pass AGREES on but that don't fit their sentence
(the blind spot of disagreement-based flagging). LLM = judge, never author: only words
returned VERBATIM from the block are kept — it cannot inject anything. PARAGRAPHS get the
LLM context-plausibility check; HEADINGS get a deterministic orphan-word check against the
book vocabulary + the section paragraph they title. Flag-never-fix; the viewer shows the
flags as soft dotted review hints."""
import collections as _collections
import difflib
import json
import os

from .ollama import _ollama_text, _parse_obj, run_pages
from .textnorm import DIGIT, LATIN, fix_punct, norm

DETECT_MODE = 'detect-v1'
DETECT_PROMPT = (
    "متنِ زیر از OCRِ یک کتابِ فارسیِ قدیمی است و ممکن است چند واژه به‌خاطرِ خطای OCR غلط باشند "
    "(واژه‌هایی که در این جمله بی‌معنی‌اند یا واژهٔ واقعیِ فارسی نیستند). فقط با تکیه بر معنا و دستورِ جمله، "
    "واژه‌های مشکوک را عیناً همان‌گونه که در متن آمده‌اند فهرست کن. چیزی تغییر نده و واژهٔ تازه پیشنهاد نده. "
    "اسم‌های خاص را مشکوک نشمار مگر آشکارا خراب باشند.\n"
    'خروجی فقط JSON: {"suspect":["..."]}.\n\nمتن:\n%s\nJSON:'
)


def _detect_vocab(manifest, out):
    """The book's own confident vocabulary (normalized words used >=2x on non-dup pages)."""
    freq = _collections.Counter()
    for m in manifest:
        if m.get('dup_of'):
            continue
        lp = f'{out}/layout/{m["id"]}.json'
        if not os.path.exists(lp):
            continue
        for b in json.load(open(lp)):
            if b.get('type') == 'figure':
                continue
            for w in (b.get('ctext', b.get('text', '')) or '').split():
                n = norm(w)
                if n and not DIGIT.search(w):
                    freq[n] += 1
    return {n for n, c in freq.items() if c >= 2 and len(n) >= 3}


def detect_stage(manifest, out, model, jobs=1):
    """Flag words the agreement-based selector misses, for human review. PARAGRAPHS: LLM context-plausibility (a word
    meaningless in its sentence, e.g. سدت→مدت). HEADINGS (short, little context): deterministic ORPHAN check — a word
    absent from the book's own vocabulary AND from the section paragraph the heading titles (a real heading restates
    its section's topic). No dictionary, no LLM-author.
    Stores per-block '_suspect' (normalized, VERBATIM words only — never injects); never edits text. Resumable."""
    vocab = _detect_vocab(manifest, out)

    def _page(m):
        lp = f'{out}/layout/{m["id"]}.json'
        if not os.path.exists(lp):
            return (0, 0)
        blocks = json.load(open(lp))
        dirty = False
        scanned = flagged = 0
        for bi, b in enumerate(blocks):
            tp = b.get('type')
            if tp not in ('paragraph', 'heading') or b.get('_detect_mode') == DETECT_MODE:
                continue
            t = fix_punct(b.get('ctext', b.get('text', '')) or '')
            wc = [w for w in t.split() if norm(w)]
            present = {norm(w) for w in wc}
            sus = []
            if tp == 'paragraph':
                if len(norm(t)) >= 12 and len(wc) >= 3:   # need enough context for the plausibility judgment
                    try:
                        obj = _parse_obj(_ollama_text(model, DETECT_PROMPT % t))
                    except Exception:
                        obj = None
                    if isinstance(obj, dict):
                        for s in (obj.get('suspect') or []):
                            ns = norm(s)
                            if ns and ns in present and ns not in sus:
                                sus.append(ns)
            else:   # heading: orphan-word check against the book vocabulary + the section paragraph below it
                sect = set()
                for nb in blocks[bi + 1:bi + 3]:
                    if nb.get('type') == 'paragraph':
                        sect = {norm(w) for w in (nb.get('ctext', nb.get('text', '')) or '').split() if norm(w)}
                        break
                if sect:   # only section headings (a body paragraph to judge against) — skips TOC / figure titles
                    for w in wc:
                        nw = norm(w)
                        if len(nw) < 3 or DIGIT.search(w) or LATIN.search(w) or nw in vocab:
                            continue
                        if any(nw == sw or difflib.SequenceMatcher(None, nw, sw).ratio() >= 0.8 for sw in sect):
                            continue
                        if nw not in sus:
                            sus.append(nw)
            b['_suspect'] = sus
            b['_detect_mode'] = DETECT_MODE
            dirty = True
            scanned += 1
            flagged += len(sus)
        if dirty:
            json.dump(blocks, open(lp, 'w'), ensure_ascii=False)
        return (scanned, flagged)

    res = [r for r in run_pages(manifest, _page, jobs) if r]
    scanned = sum(r[0] for r in res)
    flagged = sum(r[1] for r in res)
    print(f"  detect: scanned {scanned} blocks; flagged {flagged} suspect words (paragraph-context + heading-validity)")
