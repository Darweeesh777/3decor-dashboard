"""Fills a draft expense from the text the browser read off a receipt photo.

Reading a photo makes mistakes, so the rule is strict: a figure is used only when the readings agree on it, and the
engineer is asked to check it even then. Handwriting is often unreadable; those fields stay empty.
"""
import re
from datetime import date, timedelta

from projects.formatting import CENT

from .base import Draft
from .numbers import read_number
from .rules import RuleParser
from .text import normalize, one_edit_apart, tokenize, without_al

# The amount is the number next to one of these words. The first group found wins: the net is after any discount.
TOTALS = [{"صافي", "مطلوب", "net"}, {"اجمالي", "total"}, {"مبلغ"}]
CHECK = "اتقرا من الصورة. راجعه."
UNCLEAR = {
    "amount": "المبلغ مش واضح في الصورة. اكتبه.", "date": "التاريخ مش واضح في الصورة. اختاره.",
    "method": "طريقة الدفع مش واضحة في الصورة. اختارها.", "project": "اختار المشروع.", "item": "اختار البند.",
    "category": "اختار النوع: خامات ولا مصنعية؟",
}
_DATE = re.compile(r"(?<![\d/.\-])(\d{1,4})\s*[/\-.\\]\s*(\d{1,2})\s*[/\-.\\]\s*(\d{1,4})(?![\d/\-\\])")
SPLIT = object()  # two different values: nobody can tell which one is right


def _like(token, words):
    w = without_al(token.norm.removeprefix("و"))
    return w in words or any(len(x) > 3 and one_edit_apart(w, x) for x in words)


def _one(values):
    values = set(values)
    return None if not values else values.pop() if len(values) == 1 else SPLIT


def _numbers(tokens):
    i, out = 0, []
    while i < len(tokens):
        n = read_number(tokens, i)
        if n and n.end > i:
            if len(tokens[i].norm) < 10 and n.value != 0:  # longer digit strings are phone or tax numbers
                out.append(n)
            i = n.end
        else:
            i += 1
    return out


def _amount(lines):
    for words in TOTALS:
        found = []
        for tokens in lines:
            at = next((i for i, t in enumerate(tokens) if t.type == "word" and _like(t, words)), None)
            if at is None:
                continue
            numbers = _numbers(tokens[at + 1:]) or _numbers(tokens[:at])
            money = [n for n in numbers if n.money]
            found += [n.value if n.value else SPLIT for n in money or numbers]
        if found:
            return SPLIT if SPLIT in found else _one(found)
    values = [n.value for tokens in lines for n in _numbers(tokens) if n.money]
    return _one(v if v else SPLIT for v in values)


def _day(match, today):
    a, b, c = (int(x) for x in match.groups())
    if len(match[1]) == 4:  # Arabic text often comes out reversed, so day and month are told apart only by size
        if (b > 12) == (c > 12) and b != c:
            return None
        year, month, day = a, min(b, c), max(b, c)
    else:
        year, month, day = c + 2000 if c < 100 else c, b, a
        if month > 12 >= day:
            month, day = day, month
    try:
        d = date(year, month, day)
    except ValueError:
        return None
    return d if today - timedelta(days=3 * 366) <= d <= today else None


def _date(text, today):
    matches = list(_DATE.finditer(text))
    return _one(_day(m, today) or SPLIT for m in matches)


def _method(lines):
    words = [t for tokens in lines for t in tokens if t.type == "word"]
    cash = sum(without_al(t.norm) in {"نقدا", "نقدي", "نقد", "كاش"} or one_edit_apart(t.norm, "نقدا") for t in words)
    if any(t.norm in {"انستاباي", "instapay", "تحويل"} for t in words):
        return SPLIT if cash else "bank"
    if not any(without_al(t.norm) == "شيك" for t in words):
        return "cash"
    # A printed "نقدًا / شيك رقم" names both; the engineer's own word is the second "نقدًا"
    return "cash" if cash > 1 else SPLIT


def _description(lines):
    for tokens in lines:
        about = any(_like(t, {"ذلك"}) for t in tokens)
        at = next((i for i, t in enumerate(tokens) if t.type == "word" and (_like(t, {"بيان"}) or about and _like(t, {"قيمه", "مقابل"}))), None)
        if at is None:
            continue
        words = []
        for t in tokens[at + 1:]:
            if t.type == "sep" and not words:
                continue
            if t.type not in ("word", "num", "sep", "stop") or (t.type == "word" and len(t.norm) < 2):
                break
            if t.type in ("word", "num"):
                words.append(t.text)
        if any(w.isalpha() and len(w) > 2 for w in words):
            return " ".join(words)[:200]
    return ""


def _read(text, context):
    text = normalize_marks(text)
    plain = normalize(text)
    lines = [tokenize(line) for line in text.splitlines() if line.strip()]
    description = _description(lines)
    words = re.sub(r"[\d.،,:;؛!؟?\n]+", " ", description or text)
    guess = RuleParser().parse(f"صرفت 1 جنيه {words}", context)
    item, category = (guess[0].item, guess[0].category) if len(guess) == 1 else (None, "")
    return {"amount": _amount(lines), "date": _date(plain, context.today), "method": _method(lines),
            "description": description, "item": item, "category": category}


def normalize_marks(text):
    """The Arabic comma is often read as ء: "رملء نقلة"."""
    return re.sub(r"(?<=[^\Wاويىآأؤئ])ء(?=\s)", "،", text)


def read_receipt(texts, context):
    """One draft from one or more readings of the same photo. `issues` also holds a note on every figure to check."""
    reads = [_read(t, context) for t in texts if t.strip()]
    d = Draft(kind="expense")
    for name in ("amount", "date", "method", "item", "category"):
        value = _one(r[name] for r in reads if r[name] not in (None, ""))
        if value is SPLIT or value is None:
            d.issues[name] = UNCLEAR[name]
        else:
            setattr(d, name, value)
            if name in ("amount", "date"):
                d.issues[name] = CHECK
    if d.amount:
        d.amount = d.amount.quantize(CENT)
    d.description = max((r["description"] for r in reads), key=lambda t: (bool(t), -len(t)), default="")
    d.issues["project"] = UNCLEAR["project"]
    return d
