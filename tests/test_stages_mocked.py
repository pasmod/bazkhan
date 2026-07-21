"""Stage tests with the model calls mocked — behavior contracts, no Ollama."""
import json

from PIL import Image

import bazkhan.correct as correct_mod
import bazkhan.detect as detect_mod
import bazkhan.zoom as zoom_mod
from bazkhan.correct import correct_stage
from bazkhan.detect import detect_stage
from bazkhan.zoom import zoom_stage


def _book(tmp_path, blocks, pid='0001r'):
    (tmp_path / 'layout').mkdir(exist_ok=True)
    (tmp_path / 'units').mkdir(exist_ok=True)
    (tmp_path / 'layout' / f'{pid}.json').write_text(json.dumps(blocks, ensure_ascii=False))
    Image.new('L', (1000, 1400), 255).save(tmp_path / 'units' / f'{pid}.png')
    return [{'id': pid, 'unit': f'units/{pid}.png'}]


def test_correct_single_digit_lock(tmp_path, monkeypatch, capsys):
    man = _book(tmp_path, [
        {'type': 'paragraph', 'bbox': [0, 0, 500, 100], 'text': 'سال ۱۳۴۶ زا ایران'},
        {'type': 'heading', 'bbox': [0, 200, 500, 300], 'text': 'سرفصل'},
    ])
    # model "fixes" زا->از but also corrupts the digit in block 0; block 1 gets Latin injected
    monkeypatch.setattr(correct_mod, '_ollama_text',
                        lambda model, prompt: json.dumps(['سال ۱۳۴۷ از ایران', 'سرفصل abc'], ensure_ascii=False))
    correct_stage(man, str(tmp_path), 'mock')
    blocks = json.loads((tmp_path / 'layout' / '0001r.json').read_text())
    assert blocks[0]['ctext'] == 'سال ۱۳۴۶ زا ایران'   # digit changed -> locked to raw
    assert blocks[1]['ctext'] == 'سرفصل'               # Latin-guard -> locked to raw
    assert all(b['_correct_mode'] == 'single-v1' for b in blocks)


def test_correct_single_applies_good_fix(tmp_path, monkeypatch):
    man = _book(tmp_path, [{'type': 'paragraph', 'bbox': [0, 0, 500, 100], 'text': 'زا ایران'}])
    monkeypatch.setattr(correct_mod, '_ollama_text',
                        lambda model, prompt: json.dumps(['از ایران'], ensure_ascii=False))
    correct_stage(man, str(tmp_path), 'mock')
    blocks = json.loads((tmp_path / 'layout' / '0001r.json').read_text())
    assert blocks[0]['ctext'] == 'از ایران'
    assert blocks[0]['text'] == 'زا ایران'             # raw never overwritten


def test_correct_ensemble_uses_zoom(tmp_path, monkeypatch):
    man = _book(tmp_path, [{'type': 'paragraph', 'bbox': [0, 0, 500, 100],
                            'text': 'قله ۵۶۷۱ کهن', 'text_zoom': 'قله ۵۶۷۱ کهن‌تر'}])
    monkeypatch.setattr(correct_mod, '_ollama_text', lambda model, prompt: 'قله ۵۶۷۱ کهن‌تر')
    correct_stage(man, str(tmp_path), 'mock')
    blocks = json.loads((tmp_path / 'layout' / '0001r.json').read_text())
    assert blocks[0]['ctext'] == 'قله ۵۶۷۱ کهن‌تر'
    assert blocks[0]['_correct_mode'] == 'ensemble-v2'


def test_zoom_only_paragraphs_and_guards(tmp_path, monkeypatch):
    man = _book(tmp_path, [
        {'type': 'paragraph', 'bbox': [100, 100, 900, 300], 'text': 'متن بدنه صفحه با چند واژه'},
        {'type': 'title', 'bbox': [100, 400, 900, 500], 'text': 'عنوان'},
    ])
    monkeypatch.setattr(zoom_mod, '_ollama_img', lambda model, b64: 'متن بدنه صفحه با چند واژه')
    zoom_stage(man, str(tmp_path), 'mock')
    blocks = json.loads((tmp_path / 'layout' / '0001r.json').read_text())
    assert blocks[0]['text_zoom'] == 'متن بدنه صفحه با چند واژه'
    assert 'text_zoom' not in blocks[1]                # titles never zoomed

    # length-outlier reading is dropped to ''
    man2 = _book(tmp_path, [{'type': 'paragraph', 'bbox': [100, 100, 900, 300],
                             'text': 'متن بدنه صفحه با چند واژه'}], pid='0002r')
    monkeypatch.setattr(zoom_mod, '_ollama_img', lambda model, b64: 'کوتاه')
    zoom_stage(man2, str(tmp_path), 'mock')
    blocks = json.loads((tmp_path / 'layout' / '0002r.json').read_text())
    assert blocks[0]['text_zoom'] == ''


def test_detect_keeps_only_verbatim_words(tmp_path, monkeypatch):
    man = _book(tmp_path, [
        {'type': 'paragraph', 'bbox': [0, 0, 500, 100], 'text': 'نمودار سدت سلطنت شاهان ایران'},
    ])
    # model flags one real word and tries to inject one that is not in the text
    monkeypatch.setattr(detect_mod, '_ollama_text',
                        lambda model, prompt: json.dumps({'suspect': ['سدت', 'جعلی']}, ensure_ascii=False))
    detect_stage(man, str(tmp_path), 'mock')
    blocks = json.loads((tmp_path / 'layout' / '0001r.json').read_text())
    assert blocks[0]['_suspect'] == ['سدت']
    assert blocks[0]['text'] == 'نمودار سدت سلطنت شاهان ایران'   # flag-never-fix


def test_detect_heading_orphan_check(tmp_path, monkeypatch):
    man = _book(tmp_path, [
        {'type': 'heading', 'bbox': [0, 0, 500, 80], 'text': 'نمرت آبایی'},
        {'type': 'paragraph', 'bbox': [0, 100, 500, 300], 'text': 'مهاجرت آریایی‌ها به فلات ایران و تاریخ آنان و نیز مهاجرت اقوام دیگر'},
    ])
    monkeypatch.setattr(detect_mod, '_ollama_text',
                        lambda model, prompt: json.dumps({'suspect': []}, ensure_ascii=False))
    detect_stage(man, str(tmp_path), 'mock')
    blocks = json.loads((tmp_path / 'layout' / '0001r.json').read_text())
    assert 'آبایی' in blocks[0]['_suspect'][0] or blocks[0]['_suspect']   # orphan word flagged, no LLM involved
