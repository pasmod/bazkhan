from bazkhan.ocr import parse_blocks
from bazkhan.ollama import _parse_arr, _parse_obj


def test_parse_blocks_fenced_json():
    r = '```json\n[{"type":"paragraph","bbox":[10,20,500,80],"text":"متن"}]\n```'
    out = parse_blocks(r)
    assert out == [{'type': 'paragraph', 'bbox': [10, 20, 500, 80], 'text': 'متن'}]


def test_parse_blocks_clamps_and_drops():
    r = '[{"type":"figure","bbox":[-5,0,1200,900],"text":""},{"type":"x","bbox":[10,10,10,20],"text":"zero-width"},{"bad":1}]'
    out = parse_blocks(r)
    assert out == [{'type': 'figure', 'bbox': [0, 0, 1000, 900], 'text': ''}]


def test_parse_blocks_no_array():
    assert parse_blocks('sorry, no JSON here') is None


def test_parse_arr():
    assert _parse_arr('noise ["a","b"] trailing') == ['a', 'b']
    assert _parse_arr('```\n[1,2]\n```') == [1, 2]
    assert _parse_arr('nothing') is None
    assert _parse_arr('[broken') is None


def test_parse_obj():
    assert _parse_obj('x {"suspect":["w"]} y') == {'suspect': ['w']}
    assert _parse_obj('no braces') is None
