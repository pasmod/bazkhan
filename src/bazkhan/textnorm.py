"""Shared Persian text normalization: character classes, digit handling, punctuation.

Everything here is pure text -> text; no I/O, no models. The comparison key `norm`
strips BOTH Latin and Persian punctuation (a key that kept Persian `، ؛ ؟` fragmented
the book lexicon: `ایران،` != `ایران`)."""
import re

NUM = r'[0-9۰-۹٠-٩.,\-\s]+'
# a page-number cell must contain at least one REAL digit — unlike NUM, this rejects markdown
# separators like '---' that would otherwise be mistaken for a page number in TOC tables.
NUM_PAGE = re.compile(r'[0-9۰-۹٠-٩.,\-\s]*[0-9۰-۹٠-٩][0-9۰-۹٠-٩.,\-\s]*$')
DIGIT = re.compile(r'[0-9۰-۹٠-٩]')
NUMTOK = re.compile(r'[0-9۰-۹٠-٩]+(?:[.,٬،][0-9۰-۹٠-٩]+)*')
LATIN = re.compile(r'[A-Za-z]')
_AR = str.maketrans('يىكﮎ', 'ییکک')
_DIGIT_FA = str.maketrans('0123456789٠١٢٣٤٥٦٧٨٩', '۰۱۲۳۴۵۶۷۸۹۰۱۲۳۴۵۶۷۸۹')
_AR_DIG = str.maketrans('٠١٢٣٤٥٦٧٨٩', '۰۱۲۳۴۵۶۷۸۹')   # Arabic-Indic -> Persian digits only (Latin kept; Latin-guard)
TASHKIL = re.compile(r'[ً-ْٰٔـ]')
FOREIGN = re.compile(r'[֐-׿Ͱ-Ͽ一-鿿぀-ヿ]')   # Hebrew/Greek/CJK/Kana the VLM occasionally injects


def fa_norm(s):
    """Arabic ي/ك/ى glyph variants -> Persian ی/ک (GOTCHA: gemma3/qwen emit them)."""
    return str(s).translate(_AR)


def declean(s):
    """fa_norm + strip diacritics/tatweel + trim."""
    return TASHKIL.sub('', fa_norm(s)).strip()


def norm(s):
    """Aggressive comparison key: Persian letters only (no spacing, digits, punctuation)."""
    s = str(s).translate(_AR)
    s = re.sub(r'[‌\sً-ْـ،؛؟٪٬٫۔؍؞]', '', s)
    return re.sub(r'[^؀-ۿ]', '', s)


def _digits(s):
    """All digit characters of s, concatenated (digit-lock comparisons)."""
    return ''.join(DIGIT.findall(str(s)))


def _num_norm(s):
    """Digits only, unified to Persian ۰-۹ (numeric-window comparisons)."""
    return re.sub(r'[^۰-۹]', '', str(s).translate(_DIGIT_FA))


def fix_punct(s):
    """Persian punctuation spacing so marks attach to their word (spaced neutrals like ' ، ' ' « '
    float to the wrong side under RTL bidi and look 'not RTL'). Also normalizes the Arabic glyphs the
    VLM emits (ي ك ى, Arabic-Indic digits ٠-٩) into Persian ones — at render, so the stored
    OCR JSON stays byte-faithful/auditable but the displayed text is clean Persian."""
    s = fa_norm(str(s)).translate(_AR_DIG)
    s = re.sub(r'\s+([،؛:.!؟»\)\]…])', r'\1', s)
    s = re.sub(r'([«\(\[])\s+', r'\1', s)
    s = re.sub(r'([،؛:.!؟])(?=\S)', r'\1 ', s)
    return re.sub(r'[ \t]{2,}', ' ', s).strip()
