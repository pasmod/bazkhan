"""Stage — gate: pixel re-read of each CHANGED block -> trust verdict ('spacing' auto-
confirm, else the re-read text lands in gate/gate_raw for the viewer's green/amber/red
colouring). Includes the conservative digit-gate adjudication (numeric-window replacement
from the pixel re-read) and the pixel-meta reset used by every stage that rewrites ctext."""
import base64
import json
import os
import time
import urllib.request

from PIL import Image

from .ollama import OLLAMA, run_pages
from .textnorm import NUMTOK, _num_norm, declean, norm

Image.MAX_IMAGE_PIXELS = None


def _clear_pixel_meta(b):
    for k in ('gate', 'gate_raw', 'digit_gate_source_ctext', 'digit_gate_replacements', '_digit_gate_mode'):
        b.pop(k, None)


GATE_PROMPT = "این تصویر بخشی از یک صفحهٔ متنِ چاپیِ فارسی است. فقط متنِ دقیقِ آن را همان‌طور که چاپ شده بنویس، بدون توضیح."


def _reread(model, b64, ntok=300, tries=2):
    body = json.dumps({'model': model, 'images': [b64], 'stream': False, 'think': False, 'prompt': GATE_PROMPT,
                       'options': {'temperature': 0, 'num_predict': ntok}}).encode()
    for k in range(tries):
        try:
            r = urllib.request.Request(OLLAMA, data=body, headers={'Content-Type': 'application/json'})
            return json.loads(urllib.request.urlopen(r, timeout=300).read()).get('response', '').strip()
        except Exception:
            if k == tries - 1:
                return ''
            time.sleep(2)


def gate_stage(manifest, out, model, jobs=1):
    def _page(m):
        lp = f'{out}/layout/{m["id"]}.json'
        if not os.path.exists(lp):
            return
        blocks = json.load(open(lp))
        im = None
        changed = gated = 0
        import io
        for b in blocks:
            b.pop('gate', None)
            b.pop('gate_raw', None)
            raw, corr = b.get('text', ''), b.get('ctext')
            if not corr or corr == raw:
                continue
            changed += 1
            if norm(raw) == norm(corr):
                b['gate'] = 'spacing'
                continue
            if im is None:
                im = Image.open(f'{out}/{m["unit"]}')
            W, H = im.size
            x1, y1, x2, y2 = b['bbox']
            pw, ph = (x2-x1)*0.06, (y2-y1)*0.35
            box = (max(0, int((x1-pw)/1000*W)), max(0, int((y1-ph)/1000*H)), min(W, int((x2+pw)/1000*W)), min(H, int((y2+ph)/1000*H)))
            crop = im.crop(box)
            sc = max(1.0, 650/max(1, crop.height))
            crop = crop.resize((int(crop.width*sc), int(crop.height*sc)), Image.LANCZOS)
            buf = io.BytesIO()
            crop.save(buf, format='PNG')
            rr = _reread(model, base64.b64encode(buf.getvalue()).decode())
            b['gate'] = norm(rr)
            b['gate_raw'] = declean(rr)   # gate_raw = readable pixel candidate
            gated += 1
        apply_digit_gate_to_blocks(blocks)
        json.dump(blocks, open(lp, 'w'), ensure_ascii=False)
        print(f"  gate {m['id']}: {changed} changed ({gated} pixel-gated)")

    run_pages(manifest, _page, jobs)


# ---------------------------------------------------------------- digit-gate (local evidence adjudication)
# The ensemble corrector may choose digits from raw or zoom. If the later pixel-gate reads a third value, this
# pass only lets it override the default when the gate contains a same-order numeric window matching most of the
# corrected numbers. That resolves digit disagreements without turning the gate into a blind replacement pass.
def _num_tokens(s):
    out = []
    for m in NUMTOK.finditer(str(s or '')):
        n = _num_norm(m.group(0))
        if n:
            out.append({'text': m.group(0), 'norm': n, 'span': m.span()})
    return out


def _aligned_num(tokens, idx, total):
    return tokens[idx]['norm'] if len(tokens) == total and idx < len(tokens) else None


def _best_num_window(cnums, gnums):
    if len(cnums) < 2 or len(gnums) < len(cnums):
        return None
    best = None
    for start in range(0, len(gnums) - len(cnums) + 1):
        win = gnums[start:start + len(cnums)]
        matches = sum(1 for a, b in zip(cnums, win) if a['norm'] == b['norm'])
        score = (matches, -start)
        if best is None or score > best[0]:
            best = (score, start, win, matches)
    _, start, win, matches = best
    if matches < max(2, len(cnums) - 1):
        return None
    return start, win, matches


def _replace_spans(text, replacements):
    s = str(text)
    for start, end, repl in sorted(replacements, key=lambda x: x[0], reverse=True):
        s = s[:start] + repl + s[end:]
    return s


def _restore_digit_source(text, prior_reps):
    if not prior_reps:
        return None
    toks = _num_tokens(text)
    reps = []
    for r in prior_reps:
        try:
            idx = int(r.get('index'))
        except Exception:
            continue
        if idx < 0 or idx >= len(toks):
            continue
        if _num_norm(toks[idx]['text']) == _num_norm(r.get('to', '')) and r.get('from'):
            reps.append((*toks[idx]['span'], str(r['from'])))
    return _replace_spans(text, reps) if reps else None


def apply_digit_gate_to_blocks(blocks):
    changed = 0
    for b in blocks:
        before = (b.get('ctext'), b.get('digit_gate_source_ctext'), b.get('_digit_gate_mode'),
                  json.dumps(b.get('digit_gate_replacements'), ensure_ascii=False, sort_keys=True))
        prior_reps = b.get('digit_gate_replacements')
        source = b.get('digit_gate_source_ctext') or _restore_digit_source(b.get('ctext', ''), prior_reps) or b.get('ctext', '')
        for key in ('digit_gate_replacements', '_digit_gate_mode', 'digit_gate_source_ctext'):
            b.pop(key, None)
        if b.get('type') != 'paragraph' or not b.get('ctext') or not b.get('gate_raw'):
            if source and source != b.get('ctext') and not b.get('gate_raw'):
                b['ctext'] = source
            after = (b.get('ctext'), b.get('digit_gate_source_ctext'), b.get('_digit_gate_mode'),
                     json.dumps(b.get('digit_gate_replacements'), ensure_ascii=False, sort_keys=True))
            changed += before != after
            continue
        corr = source
        cnums = _num_tokens(corr)
        gnums = _num_tokens(b.get('gate_raw', ''))
        window = _best_num_window(cnums, gnums)
        if not window:
            if corr != b.get('ctext'):
                b['ctext'] = corr
            after = (b.get('ctext'), b.get('digit_gate_source_ctext'), b.get('_digit_gate_mode'),
                     json.dumps(b.get('digit_gate_replacements'), ensure_ascii=False, sort_keys=True))
            changed += before != after
            continue
        _, gwin, _ = window
        raw_nums, zoom_nums = _num_tokens(b.get('text', '')), _num_tokens(b.get('text_zoom', ''))
        reps, meta = [], []
        total = len(cnums)
        for idx, (c, g) in enumerate(zip(cnums, gwin)):
            if c['norm'] == g['norm']:
                continue
            raw_n = _aligned_num(raw_nums, idx, total)
            zoom_n = _aligned_num(zoom_nums, idx, total)
            if raw_n == c['norm'] and zoom_n == c['norm']:
                continue
            reps.append((*c['span'], g['text']))
            meta.append({'index': idx, 'from': c['text'], 'to': g['text'],
                         'raw': raw_n, 'zoom': zoom_n})
        if reps:
            b['ctext'] = _replace_spans(corr, reps)
            b['digit_gate_source_ctext'] = corr
            b['digit_gate_replacements'] = meta
            b['_digit_gate_mode'] = 'gate-window-v1'
        else:
            if corr != b.get('ctext'):
                b['ctext'] = corr
        after = (b.get('ctext'), b.get('digit_gate_source_ctext'), b.get('_digit_gate_mode'),
                 json.dumps(b.get('digit_gate_replacements'), ensure_ascii=False, sort_keys=True))
        changed += before != after
    return changed


def digit_gate_stage(manifest, out):
    total = 0
    for m in manifest:
        lp = f'{out}/layout/{m["id"]}.json'
        if not os.path.exists(lp):
            continue
        blocks = json.load(open(lp))
        n = apply_digit_gate_to_blocks(blocks)
        if n:
            json.dump(blocks, open(lp, 'w'), ensure_ascii=False)
            print(f"  digitgate {m['id']}: {n} blocks")
            total += n
    print(f"  digitgate: {total} blocks adjusted")
