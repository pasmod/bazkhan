from bazkhan.gate import _best_num_window, _num_tokens, _replace_spans, apply_digit_gate_to_blocks


def test_num_tokens_spans():
    toks = _num_tokens('قله ۵۶۷۱ متر و 12')
    assert [t['norm'] for t in toks] == ['۵۶۷۱', '۱۲']
    assert toks[0]['text'] == '۵۶۷۱'


def test_best_num_window_needs_two_and_majority():
    c = _num_tokens('۱۰ و ۲۰ و ۳۰')
    g = _num_tokens('۵ ۱۰ ۲۵ ۳۰')
    win = _best_num_window(c, g)
    assert win is not None
    start, gwin, matches = win
    assert start == 1
    assert matches == 2
    assert _best_num_window(_num_tokens('۱۰'), g) is None          # <2 corrected numbers
    assert _best_num_window(c, _num_tokens('۹ ۸ ۷')) is None       # no majority match


def test_replace_spans_right_to_left_order():
    assert _replace_spans('a12b34c', [(1, 3, 'XX'), (4, 6, 'YY')]) == 'aXXbYYc'


def test_apply_digit_gate_overrides_disputed_digit():
    # 3 numbers, gate matches 2 of them (>= max(2, n-1) window) and reads the third
    # differently; raw/zoom don't both back the corrected value -> gate wins on that one
    b = {'type': 'paragraph', 'bbox': [0, 0, 100, 100],
         'text': 'از ۱۰ تا ۲۰ شد ۲۸', 'text_zoom': 'از ۱۰ تا ۲۰ شد ۲۸',
         'ctext': 'از ۱۰ تا ۲۰ شد ۲۵', 'gate_raw': 'از ۱۰ تا ۲۰ شد ۳۰'}
    changed = apply_digit_gate_to_blocks([b])
    assert changed == 1
    assert b['ctext'] == 'از ۱۰ تا ۲۰ شد ۳۰'
    assert b['digit_gate_source_ctext'] == 'از ۱۰ تا ۲۰ شد ۲۵'
    assert b['digit_gate_replacements'][0]['from'] == '۲۵'


def test_apply_digit_gate_respects_raw_zoom_agreement():
    # raw AND zoom both back the corrected digit -> gate does NOT override
    b = {'type': 'paragraph', 'bbox': [0, 0, 100, 100],
         'text': 'از ۱۰ تا ۲۰ شد ۲۵', 'text_zoom': 'از ۱۰ تا ۲۰ شد ۲۵',
         'ctext': 'از ۱۰ تا ۲۰ شد ۲۵', 'gate_raw': 'از ۱۰ تا ۲۰ شد ۳۰'}
    apply_digit_gate_to_blocks([b])
    assert b['ctext'] == 'از ۱۰ تا ۲۰ شد ۲۵'
    assert 'digit_gate_replacements' not in b


def test_apply_digit_gate_one_of_two_disputed_is_too_weak():
    # with only 2 numbers the window needs BOTH to match -> a single dispute can't trigger
    b = {'type': 'paragraph', 'bbox': [0, 0, 100, 100],
         'text': 'سال ۱۰ و ۲۰', 'text_zoom': 'سال ۱۰ و ۲۰',
         'ctext': 'سال ۱۰ و ۲۵', 'gate_raw': 'سال ۱۰ و ۲۰'}
    assert apply_digit_gate_to_blocks([b]) == 0
    assert b['ctext'] == 'سال ۱۰ و ۲۵'


def test_apply_digit_gate_is_reentrant():
    b = {'type': 'paragraph', 'bbox': [0, 0, 100, 100],
         'text': 'از ۱۰ تا ۲۰ شد ۲۸', 'text_zoom': 'از ۱۰ تا ۲۰ شد ۲۸',
         'ctext': 'از ۱۰ تا ۲۰ شد ۲۵', 'gate_raw': 'از ۱۰ تا ۲۰ شد ۳۰'}
    apply_digit_gate_to_blocks([b])
    once = dict(b)
    changed = apply_digit_gate_to_blocks([b])
    assert changed == 0
    assert b == once
