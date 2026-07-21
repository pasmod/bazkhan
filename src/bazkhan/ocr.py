"""Stage 3 — layout-OCR: one local VLM call per book page -> JSON layout blocks
(type, bbox 0-1000, text). Default engine qwen3-vl; alternative engine surya-ocr-2
(better on degraded TOC/index tables, ADR-0004 documented advanced option)."""
import base64
import glob
import json
import os
import re
import time
import urllib.request

from .ollama import OLLAMA, run_pages


def layout_prompt(lang, rtl):
    d = 'right-to-left' if rtl else 'left-to-right'
    return (f"Analyze this scanned page from a {lang} ({d}) book. Return ONLY a JSON array, no prose. "
            "Each element is a layout block in natural reading order with keys: "
            '"type" (one of "title","heading","paragraph","table","figure","caption","footnote","page_number"), '
            '"bbox" ([x1,y1,x2,y2] integers 0-1000 normalized to image width and height), '
            f'"text" (exact {lang} transcription; for "table" separate cells with " | " and rows with a '
            'newline; empty string "" for "figure"). '
            "Mark EVERY photo, map, drawing, chart or diagram as a \"figure\" block - never omit it. "
            "Keep digits exactly as printed.")


def _salvage_blocks(r):
    """Rescue a truncated block array. Dense digit-heavy pages (imprint/CIP fine print) can
    send the VLM into a repetition loop that hits the token cap mid-JSON; the healthy prefix
    is still good. Decode objects one by one until the broken tail, collapsing the exact
    duplicates the loop produced. Returns None if nothing decodes."""
    dec = json.JSONDecoder()
    i = r.find('[') + 1
    out, seen = [], set()
    while i < len(r) and r[i] != ']':
        if r[i] in ' \t\r\n,':
            i += 1
            continue
        try:
            obj, i = dec.raw_decode(r, i)
        except Exception:
            break
        key = json.dumps(obj, ensure_ascii=False, sort_keys=True)
        if key not in seen:
            seen.add(key)
            out.append(obj)
    return out or None


def parse_blocks(r):
    r = re.sub(r'^```\w*', '', r.strip())
    r = re.sub(r'```$', '', r.strip())
    s, e = r.find('['), r.rfind(']')
    if s < 0:
        return None
    if e < 0:
        e = len(r) - 1
    try:
        raw = json.loads(r[s:e+1])
    except Exception:
        raw = _salvage_blocks(r[s:])
        if raw is None:
            return None
    clean = []
    for b in raw:
        try:
            x1, y1, x2, y2 = [max(0, min(1000, int(round(float(v))))) for v in b['bbox']]
            if x2 > x1 and y2 > y1:
                clean.append({'type': str(b.get('type', 'paragraph')), 'bbox': [x1, y1, x2, y2], 'text': str(b.get('text', ''))})
        except Exception:
            pass
    return clean


def layout_stage(manifest, out, model, lang, rtl, jobs=1):
    ldir = f'{out}/layout'
    os.makedirs(ldir, exist_ok=True)
    prompt = layout_prompt(lang, rtl)

    def _page(m):
        dst = f'{ldir}/{m["id"]}.json'
        if os.path.exists(dst):
            return
        img = base64.b64encode(open(f'{out}/{m["unit"]}', 'rb').read()).decode()
        body = json.dumps({'model': model, 'prompt': prompt, 'images': [img], 'stream': False, 'think': False,
                           'options': {'temperature': 0, 'num_ctx': 16384, 'num_predict': 6000}}).encode()
        t = time.time()
        try:
            resp = json.loads(urllib.request.urlopen(urllib.request.Request(OLLAMA, data=body, headers={'Content-Type': 'application/json'}), timeout=1800).read()).get('response', '')
        except Exception as ex:
            print(f"  layout {m['id']}: ERROR {ex}")
            return
        blocks = parse_blocks(resp)
        if blocks is None:
            open(f'{ldir}/{m["id"]}.raw.txt', 'w').write(resp)
            print(f"  layout {m['id']}: PARSE FAIL")
            return
        json.dump(blocks, open(dst, 'w'), ensure_ascii=False)
        print(f"  layout {m['id']}: {time.time()-t:.0f}s {len(blocks)} blocks ({sum(1 for b in blocks if b['type']=='figure')} fig)")

    run_pages(manifest, _page, jobs)


# ---------------------------------------------------------------- LAYOUT via SURYA (alternative engine)
# surya-ocr-2 (datalab) beats qwen3-vl:32b on degraded TOC/index tables and proper nouns — lower garble
# rate on every full page tested, 2-3x more correct names. It does detection + layout + OCR + reading
# order in one pass via a local llama.cpp server, and emits blocks we adapt to the schema.
# Requires: `uv tool install surya-ocr` + `brew install llama.cpp` (or set LLAMA_CPP_BINARY).
SURYA_LABELMAP = {
    'Text': 'paragraph', 'TextInlineMath': 'paragraph', 'ListItem': 'paragraph', 'ListGroup': 'paragraph',
    'Form': 'paragraph', 'Equation': 'paragraph', 'Handwriting': 'paragraph', 'Code': 'paragraph',
    'SectionHeader': 'heading', 'PageHeader': 'heading', 'Title': 'title',
    'PageFooter': 'page_number', 'Footnote': 'footnote', 'Caption': 'caption',
    'Picture': 'figure', 'Image': 'figure', 'Figure': 'figure', 'Table': 'table', 'TableOfContents': 'table',
}
_LEADER = re.compile(r'(.+?)(?:[.…]\s*){2,}\s*([0-9۰-۹][0-9۰-۹\-–,]*)\s*')


def _surya_detag(h):
    return re.sub(r'\s+', ' ', re.sub('<[^>]+>', ' ', h or '')).strip()


def _surya_toc_rows(text):
    """If a block reads like a TOC/index ('title ..... page' repeated), return 'title | page' lines (the viewer's
    table format), else None — turns Surya's flowing index text into structured two-column rows."""
    rows = _LEADER.findall(text)
    return '\n'.join(f'{t.strip()} | {p.strip()}' for t, p in rows if t.strip()) if len(rows) >= 2 else None


def _surya_page_blocks(page):
    W = page['image_bbox'][2] or 1
    H = page['image_bbox'][3] or 1
    out = []
    for b in sorted(page.get('blocks', []), key=lambda x: x.get('reading_order', 0)):
        x0, y0, x1, y1 = b['bbox']
        bb = [round(x0/W*1000), round(y0/H*1000), round(x1/W*1000), round(y1/H*1000)]
        t = SURYA_LABELMAP.get(b.get('label'), 'paragraph')
        if t == 'figure':
            out.append({'type': 'figure', 'bbox': bb, 'text': ''})
            continue
        txt = _surya_detag(b.get('html'))
        if not txt:
            continue
        toc = _surya_toc_rows(txt)
        out.append({'type': 'table', 'bbox': bb, 'text': toc} if toc else {'type': t, 'bbox': bb, 'text': txt})
    return out


def surya_layout_stage(manifest, out):
    """Replace the qwen3-vl layout stage with surya-ocr-2: one batched detection+layout+OCR pass over all page
    units, adapted to the project block schema. Overwrites layout/<id>.json for every page Surya returns."""
    import shutil as _sh
    import subprocess
    binp = _sh.which('surya_ocr') or os.path.expanduser('~/.local/bin/surya_ocr')
    if not os.path.exists(binp):
        print("  [surya] surya_ocr not found — `uv tool install surya-ocr` (+ `brew install llama.cpp`)")
        return
    ldir = f'{out}/layout'
    os.makedirs(ldir, exist_ok=True)
    raw = f'{out}/_surya_raw'
    os.makedirs(raw, exist_ok=True)
    env = {**os.environ, 'PATH': os.environ.get('PATH', '') + ':/opt/homebrew/bin:' + os.path.expanduser('~/.local/bin')}
    t = time.time()
    print(f"  [surya] surya_ocr on {out}/units ...")
    r = subprocess.run([binp, f'{out}/units', '--output_dir', raw], capture_output=True, text=True, env=env)
    paths = glob.glob(f'{raw}/**/results.json', recursive=True)
    if not paths:
        print(f"  [surya] no results.json. stderr tail:\n{r.stderr[-900:]}")
        return
    sres = json.load(open(max(paths, key=os.path.getmtime)))
    ids = {m['id'] for m in manifest}
    n = 0
    for key, pages in sres.items():
        if key not in ids:
            continue
        blocks = []
        for pg in pages:
            blocks += _surya_page_blocks(pg)
        json.dump(blocks, open(f'{ldir}/{key}.json', 'w'), ensure_ascii=False)
        n += 1
    print(f"  [surya] wrote {n} layout files ({time.time()-t:.0f}s)")
