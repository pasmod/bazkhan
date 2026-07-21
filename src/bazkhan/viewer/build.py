"""Stage — build: reconstruct each book page at the scan's true aspect ratio — every
block absolutely positioned at its bbox, figures cropped from the scan and embedded —
side by side with the scan in one self-contained offline viewer.html.

Includes the structural pre-passes (reversible, never edit OCR text): reclassify
(footnotes / mid-page year-folios), mark_suppress (text baked into figure crops, thin
decorative strips), clamp_overlaps (small VLM bbox jitter); and the display layer:
candidate selectors for low-confidence words, gate-coloured correction highlights,
suspect-word marks, uniform margins."""
import collections as _collections
import difflib
import html as _html
import json
import os
import re

from PIL import Image

from ..textnorm import DIGIT, NUM_PAGE, fix_punct, norm

Image.MAX_IMAGE_PIXELS = None

TEMPLATES = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'templates')
FONTS_SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fonts')


def _template(name):
    return open(os.path.join(TEMPLATES, name), encoding='utf-8').read()


def esc(s):
    return _html.escape(s, quote=True)


LEX = {}
LEX_SURF = {}   # auto-built book vocabulary for recurring-proper-noun candidates (book-agnostic)
SUSPECT_GLOBAL = set()    # words the detect stage flags in a MAJORITY of their occurrences (real errors, incl. recurring)


def build_suspect_global(manifest, out):
    """A detect-flagged word is shown only if the LLM flags it in >=50% of its occurrences book-wide. This keeps
    one-offs (freq 1, flagged 1/1) AND systematic recurring errors (سدت 4/4), while rescuing common real words the
    LLM mis-flags occasionally (مزبور 1/22, خشیارشا). Frequency alone can't do this — a recurring OCR error is
    frequent too. Book-agnostic; two independent signals (LLM context-implausibility + self-consistent flagging)."""
    occ = _collections.Counter()
    flg = _collections.Counter()
    for m in manifest:
        if m.get('dup_of'):
            continue
        lp = f'{out}/layout/{m["id"]}.json'
        if not os.path.exists(lp):
            continue
        for b in json.load(open(lp)):
            if b.get('type') not in ('paragraph', 'heading'):
                continue
            for w in fix_punct(b.get('ctext', b.get('text', '')) or '').split():
                n = norm(w)
                if n and not DIGIT.search(w):
                    occ[n] += 1
            for n in (b.get('_suspect') or []):
                flg[n] += 1
    SUSPECT_GLOBAL.clear()
    for n, c in flg.items():
        if n and c >= max(1, 0.5 * occ.get(n, c)):
            SUSPECT_GLOBAL.add(n)


def build_lexicon(manifest, out):
    freq = _collections.Counter()
    surf = {}
    for m in manifest:
        lp = f'{out}/layout/{m["id"]}.json'
        if not os.path.exists(lp):
            continue
        for b in json.load(open(lp)):
            if b['type'] == 'figure':
                continue
            for w in fix_punct(b.get('ctext', b.get('text', ''))).split():
                n = norm(w)
                if len(n) >= 3 and not DIGIT.search(w):
                    freq[n] += 1
                    if n not in surf or (w.isalpha() and len(w) <= len(surf[n])):
                        surf[n] = w.strip('،؛:.!؟»«()[]…')
    LEX.clear()
    LEX_SURF.clear()
    for n, c in freq.items():
        if c >= 2:
            LEX[n] = c
            LEX_SURF[n] = surf[n]


def lex_suggest(cands):
    best = None
    bs = 0.0
    cn = [norm(c) for c in cands]
    for nc in cn:
        if len(nc) < 3:
            continue
        for ln, lf in LEX.items():
            if ln in cn or abs(len(ln) - len(nc)) > 2:
                continue
            r = difflib.SequenceMatcher(None, nc, ln).ratio()
            if r >= 0.73:
                sc = r * (1 + 0.08 * min(lf, 25))
                if sc > bs:
                    bs = sc
                    best = ln
    return LEX_SURF.get(best) if best else None


def _map_source(cw_norm, sw):
    sn = [norm(x) for x in sw]
    out = [None] * len(cw_norm)
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, cw_norm, sn).get_opcodes():
        if tag == 'equal':
            for d in range(i2 - i1):
                out[i1 + d] = sw[j1 + d]
        elif tag == 'replace' and j2 > j1:
            out[i1] = ' '.join(sw[j1:j2])
    return out


def candidate_html(key, raw, corr, gate, gate_raw='', zoom='', suspect=()):
    """Corrected text where words the independent readings (raw/zoom/gate) DISAGREE on and the pixels don't
    confirm become a sparse inline <span.opt> selector of up to 3 distinct candidates (default = corrector pick).
    Confident corrections keep the gate colour. Words in `suspect` (LLM-flagged as context-implausible but agreed
    on by every OCR pass) get a low-confidence mark even though no reading disagrees."""
    suspect = set(suspect)
    chosen = corr or raw
    if not chosen.strip():
        return esc(chosen)
    cw = chosen.split()
    cn = [norm(w) for w in cw]
    rmap = _map_source(cn, raw.split())
    zmap = _map_source(cn, zoom.split()) if zoom else [None] * len(cw)
    gmap = _map_source(cn, gate_raw.split()) if gate_raw else [None] * len(cw)
    out = []
    for i, w in enumerate(cw):
        gate_pixel_ok = bool(isinstance(gate, str) and gate and gate != 'spacing' and cn[i] and cn[i] in gate)
        gate_ok = (gate == 'spacing') or gate_pixel_ok
        cands = [w]
        for mm in (rmap[i], zmap[i], gmap[i]):
            if mm and norm(mm) and norm(mm) != cn[i] and all(norm(mm) != norm(c) for c in cands):
                cands.append(mm)
        substantial = len(cn[i]) >= 2 or bool(DIGIT.search(w))
        changed = rmap[i] is None or norm(rmap[i]) != cn[i]
        if len(cands) >= 2 and not gate_ok and substantial:
            lx = lex_suggest(cands) if not DIGIT.search(w) else None
            ordered = [cands[0]] + ([lx] if lx else []) + cands[1:]
            seen = set()
            alts = []
            for c in ordered:
                if norm(c) not in seen:
                    seen.add(norm(c))
                    alts.append(c)
            out.append(f'<span class="opt" data-key="{key}_{i}" data-alts="{esc("|".join(alts[:3]))}">{esc(w)}</span>')
        elif changed and corr and corr != raw:
            orig = rmap[i] or ''
            if gate == 'spacing' or gate_ok:
                cls = 'g-ok'
            elif isinstance(gate, str) and gate and norm(orig) and norm(orig) in gate:
                cls = 'g-bad'
            elif isinstance(gate, str) and gate and gate != 'spacing':
                cls = 'g-unsure'
            else:
                cls = 'corr'
            out.append(f'<mark class="{cls}" title="OCR: {esc(orig)}">{esc(w)}</mark>')
        elif cn[i] in suspect and cn[i] in SUSPECT_GLOBAL and not DIGIT.search(w) and substantial and not gate_pixel_ok:
            # detect flag — suppressed only by a real PIXEL confirmation (not by gate=='spacing', which just means
            # raw==corr). Shown if flagged in a majority of occurrences (build_suspect_global): keeps one-offs AND
            # recurring errors (سدت), rescues common real words mis-flagged once (خشیارشا، مزبور).
            out.append(f'<span class="susp" title="OCR مشکوک — همهٔ خوانش‌ها یکی‌اند ولی در این جمله جا نمی‌افتد">{esc(w)}</span>')
        else:
            out.append(esc(w))
    return ' '.join(out)


MARGIN_X, MARGIN_T, MARGIN_B = 90, 70, 70   # uniform, professional page margins (per-mille)


def normalize_margins(blocks):
    """Fit each page's content into the same margin frame so margins are identical across all pages."""
    bb = [b['bbox'] for b in blocks if not b.get('_suppress') and (b.get('text', '').strip() or b['type'] == 'figure')]
    if not bb:
        return blocks
    cx1 = min(b[0] for b in bb)
    cy1 = min(b[1] for b in bb)
    cx2 = max(b[2] for b in bb)
    cy2 = max(b[3] for b in bb)
    cw, ch = max(1, cx2 - cx1), max(1, cy2 - cy1)
    fw, fh = 1000 - 2 * MARGIN_X, 1000 - MARGIN_T - MARGIN_B
    s = min(fw / cw, fh / ch)
    offx = MARGIN_X + (fw - cw * s) / 2
    offy = MARGIN_T + (fh - ch * s) / 2
    out = []
    for b in blocks:
        x1, y1, x2, y2 = b['bbox']
        nb = dict(b)
        nb['obbox'] = b['bbox']
        nb['bbox'] = [offx + (x1 - cx1) * s, offy + (y1 - cy1) * s, offx + (x2 - cx1) * s, offy + (y2 - cy1) * s]
        out.append(nb)
    return out


# ---- build-time structural pre-passes (rendering-only; never edit OCR text; fully reversible) ----
def reclassify_blocks(blocks):
    """Deterministic, structural-only relabeling (stores original type in '_otype'). Book-agnostic:
      · footnote: a bottom-of-page block (y1>820) whose text starts with a numbered/dash reference
        marker is a footnote, not a caption/page_number/table -> routed to the .t-footnote style.
      · year-folio: a 4-digit numeral typed 'page_number' sitting mid-page is a publication year
        (title pages), not a running folio -> relabel 'paragraph' so it isn't muted/centered."""
    fn_marker = re.compile(r'^\s*[(\[]?\s*[0-9۰-۹٠-٩]{1,3}\s*[-–.)\]]')
    for b in blocks:
        t = b.get('type')
        y1, y2 = b['bbox'][1], b['bbox'][3]
        txt = (b.get('ctext') or b.get('text') or '').strip()
        if t in ('caption', 'page_number', 'table', 'paragraph') and y1 > 820:
            first = txt.splitlines()[0] if txt else ''
            if fn_marker.match(first):
                b['_otype'] = t
                b['type'] = 'footnote'
                continue
        if t == 'page_number' and re.fullmatch(r'[0-9۰-۹٠-٩]{4}', norm(txt)) and 50 < y1 and y2 < 950:
            b['_otype'] = t
            b['type'] = 'paragraph'
    return blocks


def _area(bb):
    return max(0, bb[2] - bb[0]) * max(0, bb[3] - bb[1])


def _isect(a, c):
    return max(0, min(a[2], c[2]) - max(a[0], c[0])) * max(0, min(a[3], c[3]) - max(a[1], c[1]))


def mark_suppress(blocks):
    """Mark blocks not to render (audit-preserving '_suppress'; nothing deleted):
      · a text block >70% area-contained inside a figure bbox — already baked into the figure crop,
        so rendering it too double-prints the label.
      · a figure that is a thin decorative strip (column rule / border the VLM mistyped as figure)."""
    figs = [b for b in blocks if b.get('type') == 'figure']
    for b in blocks:
        bb = b['bbox']
        w, h = bb[2] - bb[0], bb[3] - bb[1]
        if b.get('type') == 'figure':
            if min(w, h) < 50 and max(w, h) / max(1, min(w, h)) > 5:
                b['_suppress'] = True
            continue
        if not (b.get('text') or '').strip():
            continue
        ar = _area(bb)
        if ar and any(_isect(bb, f['bbox']) / ar > 0.7 for f in figs):
            b['_suppress'] = True
    return blocks


def clamp_overlaps(blocks):
    """Fix VLM bbox jitter where one block's y2 overruns the next block's y1 by a few units, making
    absolutely-positioned blocks collide. Geometry-only (original in '_obbox_clamp'). Conservative:
    only NON-figure, non-suppressed text pairs overlapping in x by a SMALL amount (<25 per-mille) —
    never collapses genuine side-by-side / multi-column layouts."""
    items = [b for b in blocks if b.get('type') != 'figure' and not b.get('_suppress')
             and (b.get('text') or '').strip()]
    items.sort(key=lambda b: b['bbox'][1])
    for i in range(len(items) - 1):
        a, c = items[i], items[i + 1]
        ov = a['bbox'][3] - c['bbox'][1]
        xov = min(a['bbox'][2], c['bbox'][2]) - max(a['bbox'][0], c['bbox'][0])
        if 0 < ov < 25 and xov > 0 and a['bbox'][3] < c['bbox'][3] - 5:
            c['_obbox_clamp'] = list(c['bbox'])
            c['bbox'] = [c['bbox'][0], a['bbox'][3], c['bbox'][2], c['bbox'][3]]
    return blocks


BUILD_MAN = []


def block_html(out, mid, idx, b):
    if b.get('_suppress'):
        return ''
    x1, y1, x2, y2 = b['bbox']
    # RTL: right edge sits (1000-x2) from the page's right edge (using x1 mirrors the page horizontally).
    style = f'right:{(1000-x2)/10:.2f}%;top:{y1/10:.2f}%;width:{(x2-x1)/10:.2f}%;height:{(y2-y1)/10:.2f}%'
    t = b['type']
    if t == 'figure':
        ox1, oy1, ox2, oy2 = b.get('obbox', b['bbox'])    # crop from ORIGINAL scan position
        im = Image.open(f'{out}/{[m for m in BUILD_MAN if m["id"]==mid][0]["unit"]}')
        W, H = im.size
        px, py = (ox2-ox1)*0.004, (oy2-oy1)*0.004
        box = (max(0, int((ox1-px)/1000*W)), max(0, int((oy1-py)/1000*H)), min(W, int((ox2+px)/1000*W)), min(H, int((oy2+py)/1000*H)))
        os.makedirs(f'{out}/figures', exist_ok=True)
        rel = f'figures/{mid}_{idx}.png'
        im.crop(box).save(f'{out}/{rel}')
        return f'<div class="blk fig" style="{style}"><img src="{rel}"></div>'
    raw = fix_punct(b.get('text', ''))
    corr = fix_punct(b.get('ftext') or b.get('ctext', b.get('text', '')))
    if t == 'table':
        halves = b.get('table_halves') or []
        if halves and any(h.get('rows') for h in halves):
            cols = []
            for h in halves:
                rows = []
                for r in h.get('rows', []):
                    title, page = fix_punct(r.get('ctitle', r.get('title', ''))), fix_punct(r.get('page', ''))
                    if not title:
                        continue
                    if re.fullmatch(r'[-–—]+', title) or norm(title) in (norm('عنوان'), norm('صفحه')):
                        continue
                    raw_title = r.get('raw_title') or r.get('title', '')
                    mark = ' class="tt corr"' if norm(raw_title) != norm(title) else ' class="tt"'
                    tip = f' title="OCR: {esc(raw_title)}"' if raw_title and norm(raw_title) != norm(title) else ''
                    rows.append(f'<div class="te"><span{mark}{tip}>{esc(title)}</span><span class="pg">{esc(page)}</span></div>')
                if rows:
                    cols.append('<div class="tcol"><div class="th"><span>عنوان</span><span>صفحه</span></div>' + ''.join(rows) + '</div>')
            return f'<div class="blk tbl t-table" style="{style}"><div class="fitc tblgrid">' + ''.join(cols) + '</div></div>'
        ncol = 2 if (x2-x1)/1000 > 0.55 else 1
        items = []
        for line in corr.split('\n'):
            cells = [c.strip() for c in line.split('|') if c.strip()]
            if not cells:
                continue
            if all(re.fullmatch(r'[-–—]+', c) for c in cells):
                continue              # markdown separator ---|---
            if all(norm(c) in (norm('عنوان'), norm('صفحه')) for c in cells):
                continue  # repeated TOC header
            if len(cells) >= 2 and NUM_PAGE.fullmatch(cells[-1]):
                items.append(f'<div class="te"><span class="tt">{esc(" — ".join(cells[:-1]))}</span><span class="pg">{esc(cells[-1])}</span></div>')
            else:
                items.append(f'<div class="te"><span class="tt">{esc(" ".join(cells))}</span></div>')
        return f'<div class="blk tbl t-table" style="{style}"><div class="fitc tcols" style="column-count:{ncol}">' + ''.join(items) + '</div></div>'
    if b.get('style') == 'calligraphy':
        lines = [esc(fix_punct(x)) for x in str(corr or raw).splitlines() if x.strip()]
        inner_text = '<br>'.join(lines)
        if norm(corr) != norm(raw):
            inner_text = f'<mark class="corr" title="OCR: {esc(raw)}">{inner_text}</mark>'
        inner = inner_text
    else:
        zoom = fix_punct(b.get('text_zoom', ''))
        graw = fix_punct(b.get('gate_raw', ''))
        inner = candidate_html(f'{mid}_{idx}', raw, corr, b.get('gate'), graw, zoom, b.get('_suspect') or ())
    vlab = ' vlabel' if (y2 - y1) > 2.5 * (x2 - x1) and (y2 - y1) > 120 else ''   # tall-narrow map/edge label -> vertical text
    cls = f'blk t-{t}' + (' callig' if b.get('style') == 'calligraphy' else '') + vlab
    maxfs = ' data-maxfs="20"' if b.get('style') == 'calligraphy' else (' data-maxfs="14"' if t == 'footnote' else '')
    return f'<div class="{cls}" style="{style}"{maxfs}><div class="fitc" data-raw="{esc(raw)}">{inner}</div></div>'


def copy_fonts(out):
    """Copy the bundled webfonts (+ their license) next to the viewer so it's fully
    offline & self-contained. Users can drop their own .woff2 files into FONTS_SRC (or
    the output fonts/ dir) to swap the typeface."""
    import glob
    import shutil
    dst = f'{out}/fonts'
    os.makedirs(dst, exist_ok=True)
    for s in sorted(glob.glob(os.path.join(FONTS_SRC, '*.woff2'))) + sorted(glob.glob(os.path.join(FONTS_SRC, 'OFL.txt'))):
        shutil.copy(s, dst)


def build_viewer(manifest, out, rtl, title):
    global BUILD_MAN
    BUILD_MAN = manifest
    copy_fonts(out)
    build_lexicon(manifest, out)   # book vocabulary for recurring-proper-noun candidates
    build_suspect_global(manifest, out)   # which detect-flagged words to actually surface (majority-flagged)
    have = [m for m in manifest if os.path.exists(f'{out}/layout/{m["id"]}.json')]
    has_corr = has_dup = False
    opts, body = [], []
    for k, m in enumerate(have):
        blocks = json.load(open(f'{out}/layout/{m["id"]}.json'))
        blocks = clamp_overlaps(mark_suppress(reclassify_blocks(blocks)))   # structural pre-passes (reversible)
        if any(('ctext' in b and b.get('ctext') != b.get('text')) or b.get('ftext') for b in blocks):
            has_corr = True
        dup = bool(m.get('dup_of'))
        has_dup = has_dup or dup
        vw, vh = Image.open(f'{out}/{m["view"]}').size
        label = f'page {m["page"]}' + ('' if m['side'] == 'single' else f' · {m["side"]}')
        opts.append(f'<option value="{k}">{label}{" (dup)" if dup else ""}</option>')
        inner = ''.join(block_html(out, m['id'], n, b) for n, b in enumerate(normalize_margins(blocks))) or '<div class="blanknote">[blank]</div>'
        recon = f'<div class="cell"><div class="pane recon"><div class="zoomwrap">{inner}</div></div></div>'
        scan = f'<div class="cell"><div class="pane scan"><div class="zoomwrap"><img src="{m["view"]}"></div></div></div>'
        dupnote = f' · dup of {m["dup_of"]}' if dup else ''
        hdr = f'<div class="pagehdr"><span>{label}</span><span>{m["id"]} · {len(blocks)} blocks{dupnote}</span></div>'
        body.append(f'<div class="page{" dup" if dup else ""}" data-dup="{1 if dup else 0}" data-id="{m["id"]}" data-label="{label}" data-ar="{vw/vh:.4f}">{hdr}<div class="split">{recon}{scan}</div></div>')
    corr_btns = ('<button id="corrBtn" title="show corrections (green=pixel-confirmed, amber=uncertain, red=pixels back raw)">corrections</button>'
                 '<button id="rawBtn" title="show raw OCR">raw</button>') if has_corr else ''
    dup_btn = '<button id="dupBtn" title="hide near-duplicate pages">hide dups</button>' if has_dup else ''
    doc = _template('viewer.html').format(dir='rtl' if rtl else 'ltr', title=esc(title), opts=''.join(opts), body=''.join(body),
                                          n=len(have), css=_template('viewer.css'), js=_template('viewer.js'),
                                          corr_btns=corr_btns, dup_btn=dup_btn)
    open(f'{out}/viewer.html', 'w').write(doc)
    print(f"  build: viewer.html  ({len(have)} pages, corrections={has_corr}, dups={sum(1 for m in have if m.get('dup_of'))})")
