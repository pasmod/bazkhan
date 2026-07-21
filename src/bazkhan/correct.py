"""Stage — correct: per-page Farsi post-OCR correction with guardrails (digit-lock,
Latin-guard, Persian-norm). Keeps raw "text", adds "ctext" — auditable, never silently
overwrites. Paragraph blocks with a "text_zoom" (zoom stage) are ENSEMBLE-corrected
(cross-vote the two readings); other blocks use single-candidate correction. Best
corrector by task-specific bake-off: gemma3:27b."""
import json
import os
import time

from .gate import _clear_pixel_meta
from .ollama import _ollama_text, _parse_arr, run_pages
from .table import apply_table_rows, table_lexicon, table_rows_flat
from .textnorm import FOREIGN, LATIN, _digits, declean, fa_norm

ENS_PROMPT = (
"دو خوانشِ OCR از یک قطعهٔ متنِ فارسیِ چاپِ قدیمی در اختیار توست: خوانشِ A (کل‌صفحه) و خوانشِ B (بزرگ‌نمایی). "
"خوانشِ نهاییِ وفادار به متنِ چاپ‌شده را با تطبیقِ این دو بساز:\n"
"- هرجا یکی واژهٔ درست و معنادارِ فارسی است و دیگری به‌هم‌ریخته، درست را بردار.\n"
"- خوانشِ B در خواندنِ اعداد دقیق‌تر است؛ برای ارقام به B وزن بیشتری بده مگر آنکه آشکارا غلط باشد.\n"
"- برای واژه‌ها خوانشِ B را کورکورانه ترجیح نده؛ اگر B واژهٔ نامعمول/بی‌معنا می‌سازد و A شاهدِ درست‌تری دارد، شکل خوانای فارسی را از قرائنِ دو خوانش بساز.\n"
"- هرگز واژه‌ای از خودت نساز و چیزی اضافه/کم نکن؛ اگر هر دو ناخوانا بودند خوانشِ A را نگه دار.\n"
"- نیم‌فاصله را رعایت کن؛ اعراب نگذار.\nخروجی فقط خودِ متنِ نهایی، بدون توضیح.")
CORRECT_PROMPT = (
"شما ویراستار خبرهٔ متون فارسی هستید. قطعه‌های متنِ زیر از یک صفحهٔ کتابِ چاپِ قدیمیِ فارسی با OCR خوانده "
"شده‌اند و خطا دارند. هر قطعه را با کمکِ بافت و دانشِ زبانِ فارسی اصلاح کن: حروفِ جابه‌جا/افتاده/غلط، "
"نیم‌فاصله و فاصله‌گذاری، واژه‌های چسبیده یا شکسته، و غلط‌های آشکارِ OCR.\n"
"قواعدِ سخت‌گیرانه:\n"
"- هیچ عددی (فارسی یا لاتین) را تغییر نده؛ همهٔ اعداد را عیناً نگه دار.\n"
"- چیزی به محتوا اضافه یا از آن کم نکن؛ فقط واژه‌های موجود را تصحیح کن.\n"
"- اگر واژه‌ای واقعاً ناخواناست، همان خوانشِ OCR را نگه دار و از خودت چیزی نساز.\n"
"- نام‌های خاص را فقط وقتی خوانا هستند درست بنویس؛ نام یا عنوانِ تزئینیِ شدیداً مخدوش را حدس نزن.\n"
"- دقیقاً به همان تعداد و ترتیبِ قطعه‌ها خروجی بده.\n"
"خروجی فقط یک آرایهٔ JSON از رشته‌های اصلاح‌شده باشد، بدون هیچ توضیح.")


def correct_stage(manifest, out, model, jobs=1):
    ens_mode = 'ensemble-v2'
    single_mode = 'single-v1'
    table_mode = 'table-lexicon-v2'
    lex_terms = table_lexicon(manifest, out)

    def _page(m):
        lp = f'{out}/layout/{m["id"]}.json'
        if not os.path.exists(lp):
            return
        blocks = json.load(open(lp))
        table_blocks = [b for b in blocks if b.get('type') == 'table' and b.get('table_halves')]
        if table_blocks and any(b.get('_table_correct_mode') != table_mode for b in table_blocks):
            rows = table_rows_flat(blocks)
            if rows:
                prompt = (
                    "این‌ها ردیف‌های OCR شده از فهرست یک کتاب فارسی هستند. فقط غلط‌های آشکار OCR را اصلاح کن و "
                    "از واژگان پرتکرار خود همین کتاب کمک بگیر.\n"
                    "قواعد سخت:\n"
                    "- تعداد، ترتیب، block/half/i و شماره صفحه‌ها را دقیقاً حفظ کن؛ هیچ عددی را تغییر نده.\n"
                    "- اگر عنوان در واژگان کتاب نزدیک‌ترین شاهد واضح دارد، همان را انتخاب کن.\n"
                    "- اگر اطمینان نداری همان عنوان OCR را نگه دار.\n"
                    "- خروجی فقط JSON array با همان کلیدهای block, half, i, title, page باشد.\n\n"
                    "واژگان پرتکرار کتاب:\n" + "، ".join(lex_terms) + "\n\n"
                    "ردیف‌ها:\n" + json.dumps(rows, ensure_ascii=False) + "\n\nخروجی:"
                )
                try:
                    fixed = _parse_arr(_ollama_text(model, prompt))
                except Exception as ex:
                    fixed = None
                    print(f"  correct-table {m['id']}: ERROR {ex}")
                old_pages = [_digits(r.get('page', '')) for r in rows]
                new_pages = [_digits(r.get('page', '')) for r in fixed] if isinstance(fixed, list) else []
                if isinstance(fixed, list) and len(fixed) == len(rows) and new_pages == old_pages:
                    nchanged = apply_table_rows(blocks, fixed)
                    for b in table_blocks:
                        b['_table_correct_mode'] = table_mode
                    print(f"  correct-table {m['id']}: {nchanged} row titles")
                else:
                    for b in table_blocks:
                        b['_table_correct_mode'] = table_mode + '-kept'
                    print(f"  correct-table {m['id']}: kept raw rows")
        idxs = [k for k, b in enumerate(blocks) if b.get('text', '').strip() and b['type'] != 'figure']
        if not idxs:
            json.dump(blocks, open(lp, 'w'), ensure_ascii=False)
            return
        ens_all = [k for k in idxs if blocks[k]['type'] == 'paragraph' and blocks[k].get('text_zoom', '').strip()]
        ens_set = set(ens_all)
        # Legacy outputs may already have ctext from a pre-zoom correction pass. Once text_zoom exists,
        # rerun only those paragraph blocks through the ensemble path; keep prior single-pass corrections.
        ens_idx = [k for k in ens_all if blocks[k].get('_correct_mode') != ens_mode]
        sing_idx = [k for k in idxs if k not in ens_set and 'ctext' not in blocks[k]]
        if not ens_idx and not sing_idx:
            json.dump(blocks, open(lp, 'w'), ensure_ascii=False)
            return
        t = time.time()
        locked = 0
        # ensemble (paragraphs with a zoom second opinion) — per block
        for k in ens_idx:
            raw, z = blocks[k]['text'], blocks[k]['text_zoom']
            try:
                res = declean(_ollama_text(model, f"{ENS_PROMPT}\n\nخوانش A:\n{raw}\n\nخوانش B:\n{z}\n\nخوانشِ نهایی:"))
            except Exception:
                res = ''
            if not res or FOREIGN.search(res) or (_digits(res) and _digits(res) != _digits(raw) and _digits(res) != _digits(z)):
                blocks[k]['ctext'] = raw
                locked += 1
            else:
                blocks[k]['ctext'] = res
            blocks[k]['_correct_mode'] = ens_mode
            blocks[k]['_correct_model'] = model
            _clear_pixel_meta(blocks[k])
        # single-candidate (batched) — everything else
        if sing_idx:
            texts = [blocks[k]['text'] for k in sing_idx]
            prompt = CORRECT_PROMPT + "\n\nقطعه‌ها:\n" + json.dumps(texts, ensure_ascii=False) + "\n\nآرایهٔ اصلاح‌شده:"
            try:
                out_arr = _parse_arr(_ollama_text(model, prompt))
            except Exception as ex:
                out_arr = None
                print(f"  correct {m['id']}: ERROR {ex}")
            if not out_arr or len(out_arr) != len(texts):
                for k in sing_idx:
                    blocks[k]['ctext'] = blocks[k]['text']
                    blocks[k]['_correct_mode'] = single_mode
                    blocks[k]['_correct_model'] = model
                    _clear_pixel_meta(blocks[k])
            else:
                for k, ct in zip(sing_idx, out_arr):
                    raw = blocks[k]['text']
                    ct = fa_norm(ct)
                    if _digits(ct) != _digits(raw) or (LATIN.search(ct) and not LATIN.search(raw)):
                        blocks[k]['ctext'] = raw
                        locked += 1
                    else:
                        blocks[k]['ctext'] = ct
                    blocks[k]['_correct_mode'] = single_mode
                    blocks[k]['_correct_model'] = model
                    _clear_pixel_meta(blocks[k])
        print(f"  correct {m['id']}: {time.time()-t:.0f}s ensemble={len(ens_idx)} single={len(sing_idx)} ({locked} locked)")
        json.dump(blocks, open(lp, 'w'), ensure_ascii=False)

    run_pages(manifest, _page, jobs)
