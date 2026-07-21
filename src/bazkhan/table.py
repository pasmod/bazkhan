"""Stage — table (optional): dense TOC/index refinement. Whole-table OCR is brittle on
dotted-leader pages: the VLM mixes physical columns and rewrites rows. Split each table
block into its printed half-columns and ask the VLM for structured rows one half at a time.
Also home of the book-vocabulary lexicon used by the correct/calligraphy stages."""
import base64
import collections as _collections
import json
import os
import time
import urllib.request

from PIL import Image

from .ollama import OLLAMA, _parse_arr
from .textnorm import DIGIT, _digits, declean, fix_punct, norm

Image.MAX_IMAGE_PIXELS = None

TABLE_PROMPT = """این تصویر یک ستون از فهرست کتاب فارسی است. هر ردیف شامل عنوان و شماره صفحه است و میان آن‌ها نقطه‌چین آمده. متن چاپی را دقیق بخوان.
خروجی فقط JSON معتبر بده: آرایه‌ای از آبجکت‌ها با کلیدهای "title" و "page".
- عنوان‌ها را حدس نزن؛ اگر ناخواناست همان بخش خوانده‌شده را بنویس.
- اعداد فارسی را حفظ کن.
- ردیف‌های چندخطی را به یک عنوان کامل تبدیل کن.
- سرستون‌های «عنوان» و «صفحه» را حذف کن."""
TABLE_MODE = 'half-column-v2-4096'


def _ollama_table(model, b64):
    body = json.dumps({'model': model, 'images': [b64], 'prompt': TABLE_PROMPT, 'stream': False, 'think': False,
                       'options': {'temperature': 0, 'num_ctx': 8192, 'num_predict': 1800}}).encode()
    req = urllib.request.Request(OLLAMA, data=body, headers={'Content-Type': 'application/json'})
    return json.loads(urllib.request.urlopen(req, timeout=900).read()).get('response', '')


def _prep_table_crop(crop):
    import io
    sc = min(2.6, max(1.0, 1400 / max(1, max(crop.size))))
    if sc > 1.01:
        crop = crop.resize((round(crop.width * sc), round(crop.height * sc)), Image.LANCZOS)
    buf = io.BytesIO()
    crop.save(buf, format='PNG')
    return base64.b64encode(buf.getvalue()).decode()


def _clean_table_rows(rows):
    out = []
    if not isinstance(rows, list):
        return out
    for r in rows:
        if not isinstance(r, dict):
            continue
        title = fix_punct(declean(r.get('title', '')))
        page = fix_punct(declean(r.get('page', '')))
        if not title or norm(title) in {norm('عنوان'), norm('صفحه')}:
            continue
        out.append({'title': title, 'page': page})
    return out


def table_rows_flat(blocks):
    rows = []
    for bi, b in enumerate(blocks):
        if b.get('type') != 'table':
            continue
        for h in b.get('table_halves', []) or []:
            for ri, r in enumerate(h.get('rows', []) or []):
                rows.append({'block': bi, 'half': h.get('side', ''), 'i': ri,
                             'title': r.get('ctitle', r.get('title', '')), 'page': r.get('page', '')})
    return rows


def apply_table_rows(blocks, rows):
    by_key = {(r.get('block'), r.get('half'), r.get('i')): r for r in rows if isinstance(r, dict)}
    changed = 0
    for bi, b in enumerate(blocks):
        if b.get('type') != 'table':
            continue
        for h in b.get('table_halves', []) or []:
            side = h.get('side', '')
            for ri, r in enumerate(h.get('rows', []) or []):
                nr = by_key.get((bi, side, ri))
                if not nr:
                    continue
                title = fix_punct(declean(nr.get('title', '')))
                page = fix_punct(declean(nr.get('page', '')))
                if title and _digits(page) == _digits(r.get('page', '')):
                    if 'raw_title' not in r:
                        r['raw_title'] = r.get('title', '')
                    r['ctitle'] = title
                    changed += norm(title) != norm(r.get('title', ''))
    return changed


def table_lexicon(manifest, out, limit=140):
    freq = _collections.Counter()
    surf = {}
    for m in manifest:
        lp = f'{out}/layout/{m["id"]}.json'
        if not os.path.exists(lp):
            continue
        for b in json.load(open(lp)):
            if b.get('type') == 'figure':
                continue
            vals = [b.get('ctext', b.get('text', ''))]
            for h in b.get('table_halves', []) or []:
                vals += [r.get('ctitle', r.get('title', '')) for r in h.get('rows', []) or []]
            for val in vals:
                for w in fix_punct(val).split():
                    n = norm(w)
                    if len(n) >= 4 and not DIGIT.search(w):
                        freq[n] += 1
                        surf.setdefault(n, w.strip('،؛:.!؟»«()[]…'))
    return [surf[n] for n, c in freq.most_common(limit) if c >= 2]


def table_stage(manifest, out, model):
    for m in manifest:
        lp = f'{out}/layout/{m["id"]}.json'
        if not os.path.exists(lp):
            continue
        blocks = json.load(open(lp))
        todo = [k for k, b in enumerate(blocks) if b.get('type') == 'table' and b.get('_table_mode') != TABLE_MODE]
        if not todo:
            continue
        im = Image.open(f'{out}/{m["unit"]}').convert('RGB')
        W, H = im.size
        t = time.time()
        refined = calls = 0
        for k in todo:
            b = blocks[k]
            x1, y1, x2, y2 = b['bbox']
            pad_x, pad_y = (x2 - x1) * 0.01, (y2 - y1) * 0.015
            box = (max(0, int((x1 - pad_x) / 1000 * W)), max(0, int((y1 - pad_y) / 1000 * H)),
                   min(W, int((x2 + pad_x) / 1000 * W)), min(H, int((y2 + pad_y) / 1000 * H)))
            crop = im.crop(box)
            halves = []
            if crop.width > crop.height * 1.15:
                mid, ov = crop.width // 2, min(28, crop.width // 30)
                halves = [('right', crop.crop((mid - ov, 0, crop.width, crop.height))),
                          ('left', crop.crop((0, 0, mid + ov, crop.height)))]
            else:
                halves = [('full', crop)]
            table_halves = []
            for side, hc in halves:
                try:
                    resp = _ollama_table(model, _prep_table_crop(hc))
                    calls += 1
                    rows = _clean_table_rows(_parse_arr(resp))
                except Exception as ex:
                    resp, rows = f'ERROR {ex}', []
                table_halves.append({'side': side, 'rows': rows, 'raw': resp[:2000]})
            b['table_halves'] = table_halves
            b['_table_mode'] = TABLE_MODE
            if any(h['rows'] for h in table_halves):
                refined += 1
        json.dump(blocks, open(lp, 'w'), ensure_ascii=False)
        print(f"  table {m['id']}: {refined}/{len(todo)} tables refined ({calls} calls) {time.time()-t:.0f}s")
