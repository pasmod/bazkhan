import json

from bazkhan.escalate import cmd_merge, gate_verdict, select_blocks


def test_gate_verdict_green_amber_red_none():
    assert gate_verdict({'text': 'الف', 'ctext': None}) == 'none'
    assert gate_verdict({'text': 'الف', 'ctext': 'الف ب', 'gate': 'spacing'}) == 'green'
    assert gate_verdict({'text': 'الف', 'ctext': 'ب', 'gate': 'ب'}) == 'green'
    assert gate_verdict({'text': 'الف', 'ctext': 'ب', 'gate': 'الف'}) == 'red'
    assert gate_verdict({'text': 'الف', 'ctext': 'ب', 'gate': 'ج'}) == 'amber'
    assert gate_verdict({'text': 'الف', 'ctext': 'ب'}) == 'none'


def _bookdir(tmp_path, blocks):
    (tmp_path / 'layout').mkdir()
    (tmp_path / 'units').mkdir()
    (tmp_path / 'layout' / '0001r.json').write_text(json.dumps(blocks, ensure_ascii=False))
    (tmp_path / 'units' / '0001r.png').write_bytes(b'')
    return tmp_path


def test_select_blocks_signals(tmp_path):
    bd = _bookdir(tmp_path, [
        {'type': 'figure', 'bbox': [0, 0, 9, 9], 'text': ''},                              # skipped
        {'type': 'paragraph', 'bbox': [0, 0, 9, 9], 'text': 'الف', 'ctext': 'ب', 'gate': 'ج'},   # amber
        {'type': 'paragraph', 'bbox': [0, 0, 9, 9], 'text': 'خوب', '_suspect': ['خوب']},   # suspect
        {'type': 'title', 'bbox': [0, 0, 9, 9], 'text': 'عنوان'},                          # stylized
        {'type': 'paragraph', 'bbox': [0, 0, 9, 9], 'text': 'سالم'},                       # not selected
        {'type': 'heading', 'bbox': [0, 0, 9, 9], 'text': 'x', '_suppress': True},         # suppressed
    ])
    sel = select_blocks(str(bd))
    reasons = {i: rs for _, i, _, rs in sel}
    assert set(reasons) == {1, 2, 3}
    assert reasons[1] == ['gate-amber']
    assert reasons[2] == ['suspect']
    assert reasons[3] == ['stylized']


def test_merge_writes_ftext_never_touches_raw(tmp_path):
    bd = _bookdir(tmp_path, [
        {'type': 'title', 'bbox': [0, 0, 9, 9], 'text': 'خراب', 'ctext': 'خراب‌تر'},
    ])
    res = tmp_path / 'r.json'
    res.write_text(json.dumps({'0001r__b0.png': 'تاریخ شاهنشاهی', '0001r__b9.png': 'x', 'bad name': 'y', '0001r__b1.png': ''},
                              ensure_ascii=False))

    class A:
        bookdir = str(bd)
        results = [str(res)]
        model = 'claude-sonnet'
    cmd_merge(A)
    blocks = json.loads((bd / 'layout' / '0001r.json').read_text())
    assert blocks[0]['ftext'] == 'تاریخ شاهنشاهی'
    assert blocks[0]['_ftext_model'] == 'claude-sonnet'
    assert blocks[0]['text'] == 'خراب'
    assert blocks[0]['ctext'] == 'خراب‌تر'
