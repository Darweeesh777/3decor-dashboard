"""Arabic text helpers: spelling normalization, word variants, and splitting a sentence into tokens."""
import re
from dataclasses import dataclass

_MARKS = re.compile("[\u0610-\u061a\u064b-\u065f\u0670\u0640\u200b-\u200f\u202a-\u202e\u2066-\u2069]")
_LETTERS = str.maketrans("أإآٱىةؤئث٠١٢٣٤٥٦٧٨٩٫٬", "ااااي" + "هويت" + "0123456789.,")


def normalize(text):
    """أ/إ/آ→ا, ى→ي, ة→ه, ث→ت, Western digits, no vowel marks: spellings that differ only by these are equal."""
    return _MARKS.sub("", text).translate(_LETTERS).lower()


def without_al(word):
    while word.startswith("ال") and len(word) > 4:  # twice for الألوميتال, whose own first letters are also ال
        word = word[2:]
    return word


def variants(word):
    """A word with its attached و / ل / ب removed, the exact word first: وللسباك → للسباك، السباك."""
    out = [word]
    if word.startswith("و") and len(word) > 3:
        out.append(word[1:])
    for w in list(out):
        if w.startswith("لل") and len(w) > 4:
            out.append("ال" + w[2:])
        elif w[:1] in ("ل", "ب") and len(w) > 3:
            out.append(w[1:])
    return out


def keyword_key(text):
    return " ".join(without_al(w) for w in normalize(text).split())


_SOUNDS = str.maketrans({
    **dict.fromkeys("اويعءaeiouyw", ""), **dict.fromkeys("حه", "h"), "خ": "x", "ش": "$", **dict.fromkeys("غجj", "g"), **dict.fromkeys("قكcq", "k"),
    **dict.fromkeys("سص", "s"), **dict.fromkeys("تط", "t"), **dict.fromkeys("دض", "d"), **dict.fromkeys("ذزظ", "z"),
    "ب": "b", "p": "b", "ر": "r", "ف": "f", "v": "f", "ل": "l", "م": "m", "ن": "n",
})


def _sound(word):
    for pair, letter in (("sh", "$"), ("ch", "$"), ("kh", "x"), ("gh", "g"), ("th", "t"), ("ph", "f")):
        word = word.replace(pair, letter)
    word = re.sub(r"(?<=.)[hه]$", "", word)  # Hala / Halah / هاله
    return re.sub(r"(.)\1+", r"\1", word.translate(_SOUNDS))


def same_sound(a, b):
    """The same name in the two alphabets: احمد / ahmed. Loose (حسن and حسين sound alike here), so only for suggestions."""
    return a.isalpha() and b.isalpha() and a.isascii() != b.isascii() and _sound(a) == _sound(b) != ""


def one_edit_apart(a, b):
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) > len(b):
        a, b = b, a
    i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), len(a))
    return a[i:] == b[i + 1:] or a[i + 1:] == b[i + 1:]


@dataclass
class Token:
    text: str
    norm: str
    type: str  # word | num | date | sep (comma) | stop (end of sentence) | pct
    item: int | None = None  # the expense item a category word points to
    role: str = ""  # what the parser recognized it as; tokens left without a role form the description


_TOKEN = re.compile(
    r"(?P<date>(?<![\d.,])\d{1,2}[/\-]\d{1,2}(?:[/\-]\d{4}|[/\-]\d{2})?(?![\d/\-]))"
    r"|(?P<num>\d+(?:[.,،]\d+)*)"
    r"|(?P<pct>[%٪])|(?P<stop>[\n.؛;!؟?]+)|(?P<sep>[،,:()\-–—+]+)"
    r"|(?P<word>[^\W\d_]+|[$€])"
)
_CURRENCY = re.compile(r"(?<!\w)ج\s*\.\s*م\.?(?!\w)")
_TITLE = re.compile(r"(?<!\w)([أادم])\s*[./]\s*(?=[^\W\d_]{2})")
_TITLES = {"أ": "أستاذ ", "ا": "أستاذ ", "د": "دكتور ", "م": "مهندس "}


def tokenize(text):
    text = _MARKS.sub("", text).translate(str.maketrans("٠١٢٣٤٥٦٧٨٩٫٬", "0123456789.,"))
    text = _TITLE.sub(lambda m: _TITLES[m[1]], _CURRENCY.sub("جنيه", text))
    return [Token(m[0], normalize(m[0]), m.lastgroup) for m in _TOKEN.finditer(text)]
