"""Stage — calligraphy (optional): stylized display-text refinement. Crops short
title/heading/caption blocks, collects multiple local OCR readings, then applies a
constrained local text model with the book vocabulary. VERDICT from the demo-book trial:
NET-NEGATIVE as a default (fluent-but-wrong hallucinations on degraded stylized Persian)
— kept as an explicit opt-in stage; use the deterministic titlefix for the title page."""
import base64
import difflib
import json
import os
import re
import time
import urllib.request

from PIL import Image

from .gate import _clear_pixel_meta
from .ollama import OLLAMA, _ollama_text, _parse_obj
from .table import table_lexicon
from .textnorm import FOREIGN, _digits, declean, fix_punct, norm

Image.MAX_IMAGE_PIXELS = None

CALLIG_TYPES = {'title', 'heading', 'caption'}
CALLIG_MODE = 'calligraphy-v5'
CALLIG_PROMPTS = [
    ("این تصویر یک قطعهٔ کوتاه از متنِ تزئینی یا خوشنویسی‌شدهٔ فارسی در یک کتاب قدیمی است. "
     "فقط خودِ متن چاپ‌شده را دقیق بخوان. اگر چند خط است همان چند خط را حفظ کن. "
     "چیزی اضافه، خلاصه، ترجمه یا توضیح نده. خروجی فقط متن."),
    ("این برش از صفحهٔ عنوان/اهداء/سرفصل یک کتاب فارسی قدیمی است و ممکن است خوشنویسی یا فونت شکسته داشته باشد. "
     "حروف را از روی تصویر بازخوانی کن، نه از حدس آزاد. اعداد و نیم‌فاصله را عیناً نگه دار. "
     "خروجی فقط متن خوانده‌شده باشد.")
]


def _clean_callig_text(s):
    s = declean(str(s))
    s = re.sub(r'^\s*(?:متن|خوانش|نتیجه|خروجی|OCR)\s*[:：]\s*', '', s, flags=re.I)
    s = s.strip(' "\'`«»')
    s = re.sub(r'\n{3,}', '\n\n', s)
    return '\n'.join(fix_punct(x) for x in s.splitlines()).strip()


def _calligraphy_candidate(b):
    t = b.get('type')
    if t not in CALLIG_TYPES or b.get('_calligraphy_mode') == CALLIG_MODE:
        return False
    raw = declean(b.get('text', ''))
    if len(norm(raw)) < 4 or len(norm(raw)) > 150:
        return False
    words = [w for w in re.split(r'\s+', raw) if w]
    if len(words) > 24 or raw.count('\n') > 4:
        return False
    x1, y1, x2, y2 = b.get('bbox', [0, 0, 0, 0])
    w, h = x2 - x1, y2 - y1
    area = (w * h) / 1_000_000
    if w < 110 or h < 24:
        return False
    # Ordinary running headings in this book are short but physically small. Stylized display blocks are
    # relatively tall or occupy a meaningful page area.
    if h < 45 and area < 0.012:
        return False
    if t == 'caption' and area < 0.018:
        return False
    return True


def _prep_callig_crop(crop):
    import io

    from PIL import ImageFilter, ImageOps
    crop = ImageOps.autocontrast(crop.convert('L'), cutoff=0.5).filter(ImageFilter.SHARPEN).convert('RGB')
    sc = min(4.0, max(1.0, 1800 / max(1, max(crop.size))))
    if sc > 1.01:
        crop = crop.resize((round(crop.width * sc), round(crop.height * sc)), Image.LANCZOS)
    buf = io.BytesIO()
    crop.save(buf, format='PNG')
    return crop, base64.b64encode(buf.getvalue()).decode()


def _ollama_calligraphy_img(model, b64, prompt):
    body = json.dumps({'model': model, 'images': [b64], 'prompt': prompt, 'stream': False, 'think': False,
                       'options': {'temperature': 0, 'num_ctx': 8192, 'num_predict': 700}}).encode()
    req = urllib.request.Request(OLLAMA, data=body, headers={'Content-Type': 'application/json'})
    return json.loads(urllib.request.urlopen(req, timeout=900).read()).get('response', '')


def _context_near(manifest, out, pos, mid, limit=1400):
    parts = []
    lo, hi = max(0, pos - 2), min(len(manifest), pos + 3)
    for m in manifest[lo:hi]:
        if m['id'] == mid:
            continue
        lp = f'{out}/layout/{m["id"]}.json'
        if not os.path.exists(lp):
            continue
        for b in json.load(open(lp)):
            if b.get('type') in {'figure', 'table', 'page_number'}:
                continue
            txt = fix_punct(b.get('ctext', b.get('text', '')))
            if txt.strip():
                parts.append(txt.strip())
            if sum(len(x) for x in parts) > limit:
                return '\n'.join(parts)[:limit]
    return '\n'.join(parts)[:limit]


def _callig_target_lines(raw, reads):
    counts = [len([x for x in str(t).splitlines() if x.strip()]) for t in [raw] + reads]
    counts = sorted(c for c in counts if c)
    return max(1, min(3, counts[len(counts) // 2] if counts else 1))


def _repair_callig_consensus(text, sources):
    """Small Persian display-text repair: when one local reading has the whole word "مناسبت" but the
    consensus begins with a split/noisy prefix like "نام سمت", prefer the natural joined form "بمناسبت".
    This is evidence-based (requires the word in another local reading), not a book-specific phrase."""
    lines = str(text).splitlines()
    if not lines:
        return text, []
    joined_sources = norm(' '.join(sources))
    repairs = []
    if norm('مناسبت') in joined_sources:
        old = lines[0]
        lines[0] = re.sub(r'^\s*(?:نام|نما)\s+سمت\b', 'بمناسبت', lines[0], count=1)
        lines[0] = re.sub(r'^\s*(?:نامسمت|نماسمت|نماست|بناست)\b', 'بمناسبت', lines[0], count=1)
        lines[0] = re.sub(r'^\s*بناسبت(?=\s|$)', 'بمناسبت', lines[0], count=1)
        if lines[0] != old:
            repairs.append('مناسبت-prefix')
    return '\n'.join(lines), repairs


def _calligraphy_correct(model, raw, reads, near_ctx, lex_terms, book_title=''):
    n_lines = _callig_target_lines(raw, reads)
    by_line = [str(r).splitlines() for r in reads if str(r).strip()]
    prompt = (
        f"Return ONLY valid JSON: {{\"lines\":[...],\"confidence\":0-100,\"reason\":\"...\"}}.\n"
        "You are doing line-by-line consensus OCR for a short decorative Persian title/heading from an old book.\n"
        f"Build exactly {n_lines} output line(s).\n"
        "Use the crop readings as primary evidence; raw_layout_ocr is often worse for stylized text.\n"
        "Each local OCR model makes different mistakes. Keep words/fragments that are supported by at least one reading, "
        "and repair clear OCR confusions into natural Persian only when the repaired word is close to visible fragments, "
        "nearby context, the book vocabulary, or the book title. Do not add unsupported names or content. No diacritics.\n\n"
        "Data:\n" + json.dumps({
            'book_title_or_filename': book_title,
            'raw_layout_ocr': raw,
            'crop_readings': reads,
            'readings_by_line': by_line,
            'nearby_page_context': near_ctx,
            'book_vocabulary': lex_terms[:220],
        }, ensure_ascii=False) + "\n\nJSON:"
    )
    obj = _parse_obj(_ollama_text(model, prompt))
    if not isinstance(obj, dict):
        return '', 0, 'parse-fail'
    try:
        conf = float(obj.get('confidence', 0))
    except Exception:
        conf = 0
    if isinstance(obj.get('lines'), list):
        cand = '\n'.join(str(x) for x in obj.get('lines', [])[:n_lines])
    else:
        cand = str(obj.get('text', ''))
    cand = _clean_callig_text(cand)
    cand, repairs = _repair_callig_consensus(cand, [raw] + reads)
    reason = str(obj.get('reason', ''))[:500]
    if repairs:
        reason = (reason + ' | repairs=' + ','.join(repairs)).strip()
    return cand, conf, reason


def _calligraphy_accept(raw, reads, cand, conf, lex_terms):
    cand = _clean_callig_text(cand)
    if conf < 60:
        return False, 'low-confidence'
    if not cand or FOREIGN.search(cand) or not norm(cand):
        return False, 'bad-script'
    if len(cand.split()) > 26 or cand.count('\n') > 4:
        return False, 'too-long'
    cdig = _digits(cand)
    src_digits = [_digits(x) for x in [raw] + reads if _digits(x)]
    if src_digits and cdig not in src_digits:
        return False, 'digit-mismatch'
    cn = norm(cand)
    src_norms = [norm(x) for x in [raw] + reads if norm(x)]
    src_len = max([len(x) for x in src_norms] or [1])
    min_len = min([len(x) for x in src_norms] or [1])
    if len(cn) > src_len * 1.85 + 12 or len(cn) < max(3, min_len * 0.35):
        return False, 'length-outlier'
    lex_norms = {norm(t) for t in lex_terms if norm(t)}
    src_tokens = [norm(w) for txt in [raw] + reads for w in txt.split() if norm(w)]
    cand_tokens = [norm(w) for w in cand.split() if norm(w)]
    supported = 0
    for tok in cand_tokens:
        if tok in lex_norms or any(tok in s or s in tok or difflib.SequenceMatcher(None, tok, s).ratio() >= 0.72 for s in src_tokens):
            supported += 1
    if cand_tokens and supported / len(cand_tokens) < 0.25 and conf < 82:
        return False, 'weak-support'
    return True, 'accepted'


def calligraphy_stage(manifest, out, model, correct_model, book_title='', vlm_models=None):
    lex_terms = table_lexicon(manifest, out, limit=220)
    dbg_dir = f'{out}/_calligraphy'
    os.makedirs(dbg_dir, exist_ok=True)
    vlm_models = [x for x in (vlm_models or [model]) if x]
    if model not in vlm_models:
        vlm_models.insert(0, model)
    vlm_models = list(dict.fromkeys(vlm_models))
    for mi, m in enumerate(manifest):
        lp = f'{out}/layout/{m["id"]}.json'
        if not os.path.exists(lp):
            continue
        blocks = json.load(open(lp))
        todo = [k for k, b in enumerate(blocks) if _calligraphy_candidate(b)]
        if not todo:
            continue
        im = Image.open(f'{out}/{m["unit"]}').convert('RGB')
        W, H = im.size
        near_ctx = _context_near(manifest, out, mi, m['id'])
        t = time.time()
        accepted = 0
        for k in todo:
            b = blocks[k]
            raw = fix_punct(declean(b.get('text', '')))
            x1, y1, x2, y2 = b['bbox']
            px, py = (x2 - x1) * 0.08, (y2 - y1) * 0.20
            box = (max(0, int((x1 - px) / 1000 * W)), max(0, int((y1 - py) / 1000 * H)),
                   min(W, int((x2 + px) / 1000 * W)), min(H, int((y2 + py) / 1000 * H)))
            crop, b64 = _prep_callig_crop(im.crop(box))
            crop.save(f'{dbg_dir}/{m["id"]}_{k}.png')
            reads = []
            read_items = []
            for rmodel in vlm_models:
                prompts = CALLIG_PROMPTS if rmodel == model else CALLIG_PROMPTS[:1]
                for prompt in prompts:
                    try:
                        r = _clean_callig_text(_ollama_calligraphy_img(rmodel, b64, prompt))
                    except Exception as ex:
                        r = f'ERROR {ex}'
                    if r and not FOREIGN.search(r) and all(norm(r) != norm(x) for x in reads):
                        reads.append(r)
                        read_items.append({'model': rmodel, 'text': r})
            if not reads:
                try:
                    reads = [raw]
                    read_items = [{'model': 'raw', 'text': raw}]
                except Exception:
                    pass
            cand, conf, reason = _calligraphy_correct(correct_model, raw, reads, near_ctx, lex_terms, book_title)
            ok, why = _calligraphy_accept(raw, reads, cand, conf, lex_terms)
            b['style'] = 'calligraphy'
            b['calligraphy_reads'] = reads
            b['calligraphy_readings'] = read_items
            b['calligraphy_confidence'] = conf
            b['calligraphy_reason'] = reason
            b['_calligraphy_mode'] = CALLIG_MODE
            b['_calligraphy_model'] = model
            b['_calligraphy_correct_model'] = correct_model
            b['_calligraphy_status'] = why
            if ok and norm(cand) != norm(raw):
                b['ctext'] = cand
                b['_correct_mode'] = CALLIG_MODE
                b['_correct_model'] = correct_model
                _clear_pixel_meta(b)
                accepted += 1
            elif b.get('_correct_mode') == 'single-v1' or not b.get('ctext') or str(b.get('_correct_mode', '')).startswith('calligraphy'):
                # Avoid sending this block back through the generic single-candidate corrector.
                b['ctext'] = raw
                b['_correct_mode'] = CALLIG_MODE + '-kept'
                b['_correct_model'] = correct_model
        json.dump(blocks, open(lp, 'w'), ensure_ascii=False)
        print(f"  calligraphy {m['id']}: {accepted}/{len(todo)} corrected ({time.time()-t:.0f}s)")
