"""Stage — titlefix: deterministic title-page recovery. The decorative title-page heading
is the block OCR garbles worst, but a book's title is knowable book-agnostically — PDF
metadata title, else the filename stem — so we repair it DETERMINISTICALLY instead of
trusting a VLM (which read this demo book's title as «تاج شاهنشاهی ایران»/"Crown of…"
instead of «تاریخ شاهنشاهی ایران»/"History of…")."""
import difflib
import json
import os
import re

from .gate import _clear_pixel_meta
from .textnorm import fa_norm, fix_punct, norm


def _canonical_title(input_path):
    title = ''
    try:
        if str(input_path).lower().endswith('.pdf'):
            import fitz
            title = (fitz.open(input_path).metadata or {}).get('title', '') or ''
    except Exception:
        title = ''
    if len(norm(title)) < 4:                      # empty/garbage metadata -> filename stem
        title = os.path.splitext(os.path.basename(str(input_path)))[0]
    title = re.sub(r'[_\-]+', ' ', fa_norm(title))
    return re.sub(r'\s+', ' ', title).strip()


def recover_title(manifest, out, input_path, ratio_min=0.55):
    """Snap the title-page heading(s) to the canonical title (PDF metadata title, else filename stem).
    A page is treated as the title page ONLY if its title-type blocks reconstruct MOST of the canonical
    title's words (word-level alignment, ≥cover_min coverage). This is what makes it book-agnostic and
    safe: a wrong/unrelated filename, or a chapter heading that merely shares one word (ایران/شاهنشاهی),
    covers too few words and is left untouched — no char-ratio coincidence can trigger it. Scanned books
    often shoot the title page twice and dedup can miss the pair (garbled OCR differs), so we fix EVERY
    qualifying page, not just one. Raw 'text' is kept (auditable); the snap lands in 'ctext' as a normal
    highlighted, reversible correction. No hand-authored title."""
    canon = _canonical_title(input_path)
    cw_surf = [w for w in canon.split() if w]
    cw_norm = [norm(w) for w in cw_surf]
    if len(cw_norm) < 2:   # a 1-word filename ("report", "scan", "گزارش") is too weak a signal to anchor on
        print(f"  titlefix: canonical title «{canon}» has <2 words — too weak to anchor safely; skipped")
        return
    need = max(2, (len(cw_norm) * 3 + 4) // 5)   # ceil(0.6·n): a qualifying page must reconstruct most title words
    fixed = best = 0
    for m in manifest:
        lp = f'{out}/layout/{m["id"]}.json'
        if not os.path.exists(lp):
            continue
        blocks = json.load(open(lp))
        tb = [k for k, b in enumerate(blocks) if b.get('type') == 'title' and norm(b.get('ctext', b.get('text', '')))]
        if not tb:
            continue
        flat, spans = [], []
        for k in tb:
            ws = [w for w in fix_punct(blocks[k].get('ctext', blocks[k].get('text', ''))).split() if w]
            spans.append((k, len(ws)))
            flat += ws
        fn = [norm(w) for w in flat]
        out_words = list(flat)
        covered = 0
        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, fn, cw_norm).get_opcodes():
            if tag == 'equal':
                covered += i2 - i1                            # title word already correct on the page
            elif tag == 'replace' and (i2 - i1) == (j2 - j1):
                for d in range(i2 - i1):                       # positionally-aligned garbled title word
                    if difflib.SequenceMatcher(None, fn[i1 + d], cw_norm[j1 + d]).ratio() >= 0.3:
                        out_words[i1 + d] = cw_surf[j1 + d]
                        covered += 1
            # delete/insert (page/title differ in word count) -> not a covered title word
        best = max(best, covered)
        if covered < need:                                    # too little of the title present -> not the title page
            continue
        changed = pos = 0
        for k, n in spans:
            new = ' '.join(out_words[pos:pos + n])
            pos += n
            if norm(new) != norm(fix_punct(blocks[k].get('ctext', blocks[k].get('text', '')))):
                blocks[k]['ctext'] = new
                blocks[k]['_correct_mode'] = 'title-recover'
                _clear_pixel_meta(blocks[k])
                changed += 1
        if changed:
            json.dump(blocks, open(lp, 'w'), ensure_ascii=False)
            print(f"  titlefix: {m['id']} covers {covered}/{len(cw_norm)} title words; snapped {changed} block(s) -> «{canon}»")
        fixed += 1
    if not fixed:
        print(f"  titlefix: no page covers ≥{need}/{len(cw_norm)} canonical title words "
              f"(best={best}; filename may not match this book); skipped")
