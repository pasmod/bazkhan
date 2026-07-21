import json

from bazkhan.dedup import dedup_stage
from bazkhan.titlefix import recover_title


def _write(tmp_path, pid, blocks):
    (tmp_path / 'layout').mkdir(exist_ok=True)
    (tmp_path / 'layout' / f'{pid}.json').write_text(json.dumps(blocks, ensure_ascii=False))


def test_titlefix_snaps_only_real_title_page(tmp_path, capsys):
    # garbled title page: 3/4 canonical words present/alignable
    _write(tmp_path, '0001l', [
        {'type': 'title', 'bbox': [100, 100, 900, 200], 'text': 'راهنمای تاجix شاهنشاهی ایران'},
    ])
    # chapter heading sharing one word: must NOT be touched
    _write(tmp_path, '0002r', [
        {'type': 'title', 'bbox': [100, 100, 900, 200], 'text': 'پادشاهان ایران'},
    ])
    manifest = [{'id': '0001l'}, {'id': '0002r'}]
    recover_title(manifest, str(tmp_path), 'راهنمای تاریخ شاهنشاهی ایران.imgdir')
    b1 = json.loads((tmp_path / 'layout' / '0001l.json').read_text())[0]
    assert b1['ctext'] == 'راهنمای تاریخ شاهنشاهی ایران'
    assert b1['_correct_mode'] == 'title-recover'
    assert b1['text'] == 'راهنمای تاجix شاهنشاهی ایران'   # raw kept
    b2 = json.loads((tmp_path / 'layout' / '0002r.json').read_text())[0]
    assert 'ctext' not in b2


def test_titlefix_one_word_title_skipped(tmp_path, capsys):
    _write(tmp_path, '0001l', [{'type': 'title', 'bbox': [0, 0, 9, 9], 'text': 'گزارش'}])
    recover_title([{'id': '0001l'}], str(tmp_path), 'گزارش.imgdir')
    assert 'ctext' not in json.loads((tmp_path / 'layout' / '0001l.json').read_text())[0]


def test_dedup_marks_near_duplicate_same_side(tmp_path):
    text = 'این یک صفحهٔ آزمایشی است که برای همانندی نوشته شده است ' * 3
    _write(tmp_path, '0001r', [{'type': 'paragraph', 'bbox': [0, 0, 9, 9], 'text': text}])
    _write(tmp_path, '0002r', [{'type': 'paragraph', 'bbox': [0, 0, 9, 9], 'text': text + ' کمی فرق'}])
    _write(tmp_path, '0002l', [{'type': 'paragraph', 'bbox': [0, 0, 9, 9], 'text': text}])   # other side
    manifest = [{'id': '0001r', 'side': 'right'}, {'id': '0002r', 'side': 'right'}, {'id': '0002l', 'side': 'left'}]
    out = dedup_stage(manifest, str(tmp_path), 0.72)
    assert out[0]['dup_of'] is None
    assert out[1]['dup_of'] == '0001r'
    assert out[2]['dup_of'] is None          # never cross-side
    assert (tmp_path / 'manifest.json').exists()
