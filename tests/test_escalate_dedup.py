import json

from bazkhan.escalate import _bbox_iou, cmd_merge


class A:
    pass


def test_bbox_iou_basics():
    assert _bbox_iou([0, 0, 100, 100], [0, 0, 100, 100]) == 1.0
    assert _bbox_iou([0, 0, 100, 100], [200, 200, 300, 300]) == 0.0
    assert 0.3 < _bbox_iou([0, 0, 100, 100], [0, 0, 100, 150]) < 0.7


def test_merge_dup_copy(tmp_path):
    book = tmp_path
    (book / 'layout').mkdir()
    (book / 'escalate').mkdir()
    canon = [{'type': 'title', 'bbox': [100, 50, 900, 120], 'text': 'راه٤مای'}]
    twin = [{'type': 'title', 'bbox': [105, 48, 895, 125], 'text': 'راهdepartmentای'},
            {'type': 'paragraph', 'bbox': [100, 200, 900, 800], 'text': 'متن'}]
    json.dump(canon, open(book / 'layout' / '0001l.json', 'w'), ensure_ascii=False)
    json.dump(twin, open(book / 'layout' / '0002l.json', 'w'), ensure_ascii=False)
    json.dump({'0002l': '0001l'}, open(book / 'escalate' / 'dups.json', 'w'))
    rp = book / 'r.json'
    json.dump({'0001l__b0.png': 'راهنمای'}, open(rp, 'w'), ensure_ascii=False)

    a = A()
    a.bookdir = str(book)
    a.results = [str(rp)]
    a.model = 'claude-sonnet'
    cmd_merge(a)

    tb = json.load(open(book / 'layout' / '0002l.json'))
    assert tb[0]['ftext'] == 'راهنمای'
    assert tb[0]['_ftext_dupcopy'] == '0001l'
    assert 'ftext' not in tb[1]
