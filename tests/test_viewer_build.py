from bazkhan.viewer.build import (
    candidate_html,
    clamp_overlaps,
    mark_suppress,
    normalize_margins,
    reclassify_blocks,
)


def test_reclassify_footnote_and_year_folio():
    blocks = [
        {'type': 'caption', 'bbox': [100, 860, 900, 920], 'text': '۱ - Tiglat Pileasar III'},
        {'type': 'page_number', 'bbox': [400, 500, 600, 540], 'text': '۱۳۴۶'},
        {'type': 'page_number', 'bbox': [450, 960, 550, 990], 'text': '۱۲'},
    ]
    reclassify_blocks(blocks)
    assert blocks[0]['type'] == 'footnote' and blocks[0]['_otype'] == 'caption'
    assert blocks[1]['type'] == 'paragraph' and blocks[1]['_otype'] == 'page_number'
    assert blocks[2]['type'] == 'page_number'           # bottom folio untouched


def test_mark_suppress_in_figure_text_and_thin_strip():
    blocks = [
        {'type': 'figure', 'bbox': [100, 100, 900, 600], 'text': ''},
        {'type': 'caption', 'bbox': [200, 200, 800, 300], 'text': 'label inside the figure'},
        {'type': 'caption', 'bbox': [100, 700, 900, 800], 'text': 'real caption below'},
        {'type': 'figure', 'bbox': [10, 100, 40, 900], 'text': ''},   # thin strip
    ]
    mark_suppress(blocks)
    assert blocks[1].get('_suppress') is True
    assert '_suppress' not in blocks[2]
    assert blocks[3].get('_suppress') is True


def test_clamp_overlaps_small_jitter_only():
    blocks = [
        {'type': 'paragraph', 'bbox': [100, 100, 900, 310], 'text': 'a'},
        {'type': 'paragraph', 'bbox': [100, 300, 900, 500], 'text': 'b'},   # 10 overlap -> clamp
        {'type': 'paragraph', 'bbox': [100, 480, 900, 900], 'text': 'c'},   # 20 overlap -> clamp
    ]
    clamp_overlaps(blocks)
    assert blocks[1]['bbox'][1] == 310 and blocks[1]['_obbox_clamp'][1] == 300
    # genuine side-by-side columns are never clamped
    cols = [
        {'type': 'paragraph', 'bbox': [520, 100, 900, 900], 'text': 'r'},
        {'type': 'paragraph', 'bbox': [100, 150, 480, 850], 'text': 'l'},
    ]
    clamp_overlaps(cols)
    assert '_obbox_clamp' not in cols[0] and '_obbox_clamp' not in cols[1]


def test_normalize_margins_uniform_frame():
    blocks = [{'type': 'paragraph', 'bbox': [0, 0, 500, 500], 'text': 'x'}]
    out = normalize_margins(blocks)
    assert out[0]['obbox'] == [0, 0, 500, 500]
    x1, y1, x2, y2 = out[0]['bbox']
    assert x1 >= 90 and y1 >= 70 and x2 <= 910 and y2 <= 930


def test_candidate_html_marks_and_options():
    # unchanged text -> plain escape
    assert candidate_html('k', 'الف ب', 'الف ب', None) == 'الف ب'
    # corrected word, no gate to confirm -> the raw reading becomes a click-to-pick option
    h = candidate_html('k', 'زا ایران', 'از ایران', None)
    assert '<span class="opt" data-key="k_0" data-alts="از|زا">از</span>' in h
    # gate confirms the correction -> confident green mark, no selector
    h = candidate_html('k', 'زا ایران', 'از ایران', 'ازایران')
    assert 'g-ok' in h and 'class="opt"' not in h
    # a word the corrector ADDED (no raw counterpart) -> plain corr mark
    h = candidate_html('k', 'ایران', 'از ایران', None)
    assert '<mark class="corr"' in h
    # zoom disagrees and gate doesn't confirm -> click-to-pick options
    h = candidate_html('k', 'کهن دژ', 'کهن دژ', None, '', 'کهنه دژ')
    assert 'class="opt"' in h and 'data-alts=' in h
