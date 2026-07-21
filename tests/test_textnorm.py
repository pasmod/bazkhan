from bazkhan.textnorm import _digits, _num_norm, declean, fa_norm, fix_punct, norm


def test_fa_norm_arabic_glyphs():
    assert fa_norm('يك') == 'یک'
    assert fa_norm('على') == 'علی'


def test_norm_strips_persian_punctuation():
    # the lexicon-fragmentation fix: `ایران،` must equal `ایران`
    assert norm('ایران،') == norm('ایران')
    assert norm('تاریخ؛') == norm('تاریخ')
    assert norm('چرا؟') == norm('چرا')


def test_norm_strips_spacing_zwnj_latin():
    assert norm('نیم‌فاصله') == norm('نیمفاصله')
    assert norm('سال ۱۳۴۶') == 'سال۱۳۴۶'   # Persian digits are in the kept block; Latin is not
    assert norm('سال 1346') == 'سال'
    assert norm('abc') == ''


def test_declean_strips_tashkil():
    assert declean('کِتاب') == 'کتاب'
    assert declean('  متن  ') == 'متن'


def test_digits():
    assert _digits('سال ۱۳۴۶ و 12') == '۱۳۴۶12'
    assert _digits('بدون') == ''


def test_num_norm_unifies_digits():
    assert _num_norm('123') == '۱۲۳'
    assert _num_norm('٤٥') == '۴۵'
    assert _num_norm('۶۷') == '۶۷'


def test_fix_punct_attaches_marks():
    assert fix_punct('ایران ، تاریخ') == 'ایران، تاریخ'
    assert fix_punct('« کتاب »') == '«کتاب»'
    assert fix_punct('الف،ب') == 'الف، ب'


def test_fix_punct_normalizes_arabic_digits():
    assert fix_punct('٤٥') == '۴۵'
    assert fix_punct('يك') == 'یک'
