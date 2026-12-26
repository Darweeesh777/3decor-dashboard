"""Amounts written in digits or spoken Egyptian Arabic: 3,500 · 50 ألف · تلات تلاف ونص · ألف إلا ربع."""
import re
from dataclasses import dataclass
from decimal import Decimal

ONES = {"واحد": 1, "اتنين": 2, "تلاته": 3, "اربعه": 4, "خمسه": 5, "سته": 6, "سبعه": 7, "تمانيه": 8, "تمنيه": 8, "تسعه": 9, "عشره": 10}
# Used only before a scale word (تلات تلاف): alone, "ست" may simply mean "lady".
SHORT = {"تلات": 3, "تلت": 3, "اربع": 4, "خمس": 5, "ست": 6, "سبع": 7, "تمن": 8, "تمان": 8, "تماني": 8, "تسع": 9, "عشر": 10}
TEENS = {"حداشر": 11, "احداشر": 11, "اتناشر": 12, "اطناشر": 12, "تلتاشر": 13, "تلاتاشر": 13, "تلطاشر": 13, "اربعتاشر": 14, "اربعطاشر": 14,
         "خمستاشر": 15, "خمسطاشر": 15, "ستاشر": 16, "سطاشر": 16, "سبعتاشر": 17, "سبعطاشر": 17, "تمنتاشر": 18, "تمنطاشر": 18,
         "تسعتاشر": 19, "تسعطاشر": 19}
TENS = {"عشرين": 20, "تلاتين": 30, "اربعين": 40, "خمسين": 50, "ستين": 60, "سبعين": 70, "تمانين": 80, "تسعين": 90}
HUNDREDS = {"ميه": 100, "مايه": 100, "ميتين": 200, "متين": 200, "مايتين": 200}
for _p, _n in {**SHORT, "ربع": 4}.items():
    if _n < 10:
        HUNDREDS |= {_p + s: _n * 100 for s in ("ميه", "مايه", "وميه")}
SCALES = {"الف": 1000, "الاف": 1000, "تلاف": 1000, "k": 1000, "مليون": 10**6, "ملايين": 10**6}
DUALS = {"الفين": 2000, "مليونين": 2 * 10**6}
JOINED = {p + "تلاف": n * 1000 for p, n in SHORT.items()} | {"تلاتلاف": 3000, "تلتلاف": 3000}
FRACTIONS = {"نص": Decimal("0.5"), "نصف": Decimal("0.5"), "ربع": Decimal("0.25")}
CURRENCY = {"جنيه", "جنيهات", "جنيها", "جني", "ج", "egp", "le"}
FOREIGN = {"دولار", "يورو", "ريال", "درهم", "دينار", "usd", "$", "€"}
PIASTERS = {"قرش", "قروش"}

_TABLE = {}
for _type, _words in (("one", ONES), ("short", SHORT), ("teen", TEENS), ("ten", TENS), ("hundred", HUNDREDS),
                      ("scale", SCALES), ("dual", DUALS | JOINED), ("frac", FRACTIONS)):
    for _w, _v in _words.items():
        _TABLE.setdefault(_w, (_type, Decimal(_v)))


@dataclass
class Number:
    start: int
    end: int  # index after the last token, currency included
    value: Decimal | None  # None: it is an amount, but not a clear one
    money: bool = False  # a currency word follows
    by: bool = False  # introduced by ب: "بـ 3500"
    joined: bool = False  # starts with و
    word: str = ""  # type of a lone spoken word
    issue: str = ""


def _digits(text, scaled):
    """A digit string as a Decimal, or None when the separator could mean two different amounts."""
    if re.fullmatch(r"\d+(\.\d{1,2})?", text) or re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d{1,2})?", text):
        return Decimal(text.replace(",", ""))
    if scaled and re.fullmatch(r"\d+\.\d+", text):
        return Decimal(text)
    return None


def _term(tokens, i):
    """(joined with و, introduced by ب, type, value, next index) for the number word or digits at i."""
    joined = by = False
    if i < len(tokens) and tokens[i].norm == "و":
        joined, i = True, i + 1
    if i < len(tokens) and tokens[i].norm == "ب":
        by, i = True, i + 1
    if i >= len(tokens) or tokens[i].role:
        return None
    t = tokens[i]
    if t.type == "num":
        return joined, by, "digits", t.norm.replace("،", "?"), i + 1
    if t.type != "word":
        return None
    w = t.norm
    if w not in _TABLE and w.startswith("و"):
        joined, w = True, w[1:]
    if w not in _TABLE and w[:1] in ("ب", "ل"):
        by, w = by or w[0] == "ب", w[1:]
    return (joined, by, *_TABLE[w], i + 1) if w in _TABLE else None


def read_number(tokens, i, is_quantity=lambda j: False):
    """The longest number starting at token i, or None."""
    first = _term(tokens, i)
    if not first:
        return None
    joined, by, type_, value, j = first
    peek = _term(tokens, j)
    scale_next = bool(peek and peek[2] == "scale" and not peek[0])
    unclear = False
    total, cur, last, single = Decimal(0), Decimal(0), None, type_

    if type_ == "digits":
        cur = _digits(value, scale_next)
        if cur is None:
            unclear, cur = True, Decimal(1)
    elif type_ == "frac":
        if scale_next:  # نص مليون
            total, last, j = value * peek[3], None, peek[4]
        elif j < len(tokens) and tokens[j].norm in CURRENCY:
            total = value
        else:
            return None
        single = ""
    elif type_ in ("scale", "dual"):
        total, last = value, Decimal(10**6 if value >= 10**6 else 1000)
    else:
        cur = value

    prev = type_
    while type_ != "frac":
        if j + 1 < len(tokens) and tokens[j].norm == "الا":  # ألف إلا ربع
            t = _term(tokens, j + 1)
            if t and not t[0] and t[2] not in ("digits", "short", "scale"):
                cut = t[3] * (last if last and not cur else 1) if t[2] == "frac" else t[3]
                if cut < total + cur:
                    cur, j, single = cur - cut, t[4], ""
            break
        t = _term(tokens, j)
        if not t or t[1]:
            break
        conn, _, typ, val, nxt = t
        if typ == "scale" and not conn:
            if not cur or (last and val >= last):
                break
            total, cur, last = total + cur * val, Decimal(0), val
        elif typ == "hundred" and val == 100 and not conn and prev in ("one", "short"):  # تلات مية
            cur = cur * 100
        elif is_quantity(nxt):  # ألف و20 شيكارة
            break
        elif conn and typ == "frac":
            unclear = unclear or prev == "hundred"  # "مية ونص": 100.50 or 150?
            cur += val * (last if last and not cur else 1)
            prev, j, single = typ, nxt, ""
            break
        elif conn and typ == "dual" and last and val < last and not cur:
            total, last = total + val, Decimal(1000)
        elif conn and typ == "scale" and last and val < last and not cur:
            total, last = total + val, val
        elif conn and typ == "digits" and last and not cur:
            d = _digits(val, False)
            if d is None or d >= last:
                break
            cur = d
        elif typ in ("one", "short", "teen", "ten", "hundred") and (conn or (typ == "hundred" and last and not cur)):
            unit_then_ten = typ == "ten" and 0 < cur % 100 < 10 and prev == "one"
            smaller = (last and not cur) or (cur and ((cur % 1000 == 0 and val < 1000) or (cur % 100 == 0 and val < 100)))
            if not (unit_then_ten or smaller):
                break
            cur += val
        else:
            break
        prev, j, single = typ, nxt, ""
    if prev == "short":
        return None

    n = Number(i, j, None if unclear else total + cur, by=by, joined=joined, word=single if single != "digits" else "")
    if unclear:
        n.issue = "المبلغ مكتوب بطريقة ممكن تتفهم بأكتر من معنى. اكتبه بالأرقام."
    if j < len(tokens) and tokens[j].norm in FOREIGN:
        n.end, n.money, n.value, n.issue = j + 1, True, None, "المبلغ بعملة غير الجنيه. اكتبه بالجنيه."
        return n
    if j < len(tokens) and tokens[j].norm in CURRENCY:
        n.end, n.money = j + 1, True
        t = _term(tokens, n.end)
        if t and t[0] and n.value is not None:
            if t[2] == "frac":  # 3500 جنيه ونص
                n.value, n.end = n.value + t[3], t[4]
            else:
                sub = t[3] if t[2] != "digits" else _digits(t[3], False)
                if t[4] < len(tokens) and tokens[t[4]].norm in PIASTERS and sub is not None and sub < 100:
                    n.value, n.end = n.value + Decimal(sub) / 100, t[4] + 1
    if n.value is not None and not 0 < n.value < 10**12:
        n.value, n.issue = None, "المبلغ مش مظبوط."
    return n
