"""The built-in parser: local rules for Egyptian Arabic, no AI and no network.

Steps: label dates, methods, verbs and category words; read the amounts; cut the text so that each amount gets
its own entry; then fill each entry. Whatever is missing or could mean two things is left empty with a reason.
"""
from dataclasses import dataclass, field
from datetime import date, timedelta

from projects.formatting import CENT

from .base import NOT_MENTIONED, Draft, EntryParser
from .names import CREW, SKIP, TITLES, Mention, NameIndex
from .numbers import CURRENCY, ONES, SHORT, read_number
from .text import normalize, tokenize, variants, without_al

SPENT = {"صرفت", "صرفنا", "دفعت", "دفعنا", "اشتريت", "اشترينا", "شريت", "جبت", "جبنا", "حاسبت", "حاسبنا", "اديت", "ادينا", "سددت",
         "مصروف", "مصاريف", "اتصرف", "اتدفع"}
RECEIVED = {"استلمت", "استلمنا", "قبضت", "قبضنا", "حصلت", "حصلنا", "وصلني", "وصلنا", "جالي", "جالنا", "دفعلي", "دفعلنا", "بعتلي", "حولي",
            "حوللي", "حولنا", "حوللنا", "تحصيل"}
CLIENT_PAID = {"دفع", "سدد", "حول", "بعت", "سلمني", "سلمنا", "اداني", "ادانا", "عطاني", "اداتني", "سلمتني"}  # a payment only when a client is named in front of it
TOOK = {"خدت", "اخدت", "خدنا"}  # a payment only when taken from a client
CUSTOMER = {"عميل", "عميله", "زبون", "زبونه"}  # the client without a name: "عميل شقة المتميز"
OWNER = {"صاحب", "صاحبه"}  # the client only in front of a project: "صاحب المحل" is a supplier
NOT_DONE = {"هدفع", "هصرف", "هستلم", "هشتري", "هجيب", "هحاسب", "حدفع", "لازم", "محتاج", "محتاجين", "عايز", "عايزين", "المفروض", "لسه",
            "مدفعتش", "مصرفتش", "ماصرفتش", "مادفعتش", "مستلمتش", "ماستلمتش", "دفعتش", "صرفتش", "استلمتش", "رجعت", "رجعلي", "مرتجع", "استرديت", "خصم", "بكره"}
NOT_AN_ENTRY = {"باقي", "الباقي", "متبقي", "المتبقي", "فاضل", "الفاضل", "مجموع", "المجموع", "اجمالي", "الاجمالي", "يعني", "كله", "كلهم", "اصل"}
CASH, WALLET = {"كاش", "نقدي", "نقدا"}, {"فودافون", "اتصالات", "اورنج", "محفظه"}
BANK, CHEQUE = {"تحويل", "حواله", "انستاباي", "انستا", "بنك", "بنكي", "instapay"}, {"شيك"}
TYPES = {"مقدم": "deposit", "عربون": "deposit", "قسط": "installment", "مرحليه": "progress", "نهاييه": "final", "اخيره": "final"}
# Units that make the number before them a quantity, not an amount.
UNITS = {"شيكاره", "شكاره", "شكاير", "متر", "امتار", "كيلو", "طن", "علبه", "علب", "كرتونه", "كراتين", "نفر", "يوم", "ايام", "قطعه", "قطع", "لوح",
         "الواح", "ساعه", "ساعات", "نقله", "نقلات", "لفه", "لفات", "رول", "جردل", "بستله", "دور", "ادوار", "اوضه", "اوض", "حمام", "عربيه", "عربيات",
         "عامل", "عمال", "صنايعيه", "سم", "مم", "لتر", "مره"}
NUMBERED = {"دور", "رقم", "بلوك", "قطعه", "مجاوره", "عماره", "شقه", "فيلا", "حي", "شارع", "تليفون", "موبايل"}
STOP = {"في", "علي", "من", "عن", "ع", "ب", "مع", "عشان", "علشان", "عند", "الي", "لحد", "كان", "كانت", "ده", "دي", "و", "كمان", "برضه", "تمن", "حساب",
        "بتاريخ", "يوم", "مبلغ", "دفعه", "فلوس", "اللي"}
FILLER = (STOP - {"حساب"}) | {"ل", "ال", "انا", "احنا", "بمبلغ", "قيمه", "بقيمه", "جزء", "تاني", "خلاص", "بتاع", "بتاعه", "بتاعت"}
# Words between a trade word and what it works on: "خامات تأسيس الكهرباء" is still one thing.
LINKS = {"تاسيس", "تشطيب", "تركيب", "لزق", "اعمال", "شغل", "حساب", "مواد", "لوازم", "مستلزمات", "طلبات", "بضاعه"}
STARTS_WITH_WAW = {"وزره", "وزر", "ورق", "ونش", "وصلات", "وصله", "ورشه", "ورش", "وسط", "وزن", "وش", "واجهه", "وقت", "وليد", "وايل", "وحيد", "واحد", "ورنيش"}
MONTHS = {"يناير": 1, "فبراير": 2, "مارس": 3, "ابريل": 4, "مايو": 5, "يونيو": 6, "يونيه": 6, "يوليو": 7, "يوليه": 7, "اغسطس": 8, "سبتمبر": 9,
          "اكتوبر": 10, "نوفمبر": 11, "ديسمبر": 12}
DAYS = {"الاتنين": 0, "التلات": 1, "الاربع": 2, "الاربعاء": 2, "الخميس": 3, "الجمعه": 4, "السبت": 5, "الاحد": 6}

# Said, but not enough to know the day or the method.
VAGUE = {
    "date": ({"اسبوع", "شهر", "سنه", "ماضي", "فات", "فاتت", "بكره", "بكرا"} | set(MONTHS) | set(DAYS), "التاريخ مش واضح. اختاره."),
    "method": ({"فيزا", "كارت", "كريديت", "اجل", "تقسيط"}, "طريقة الدفع مش واضحة. اختارها."),
}

NEEDED = {
    "kind": "حدد: مصروف ولا دفعة من العميل؟", "amount": "اكتب المبلغ.", "project": "اختار المشروع.", "item": "اختار البند.", "category": "اختار النوع: خامات ولا مصنعية؟",
    **NOT_MENTIONED,
}


@dataclass
class Entry:
    tokens: list
    number: object = None
    kind: str = ""
    own_verb: bool = False
    mentions: list = field(default_factory=list)
    dates: list = field(default_factory=list)
    issues: dict = field(default_factory=dict)


def _is(token, words):
    return any(v in words for v in variants(token.norm))


class RuleParser(EntryParser):
    def parse(self, text, context):
        self.today = context.today
        self.names = NameIndex(context.projects)
        words = context.keywords.keys() | context.items.keys()
        self.keywords = {tuple(k.split()): (context.keywords.get(k, ""), context.items.get(k)) for k in words}
        self.longest = max((len(k) for k in self.keywords), default=0)
        sentences, current = [], []
        for t in tokenize(text):
            if t.type == "stop":
                sentences.append(current)
                current = []
            else:
                current.append(t)
        sentences.append(current)

        drafts, header = [], []
        for tokens in filter(None, sentences):
            entries = self._entries(tokens)
            if len(entries) == 1 and entries[0].number is None and not entries[0].kind and not self._has_thing(tokens):
                # A line with only a project or a date ("شقة التجمع:") describes the lines after it.
                if entries[0].mentions or entries[0].dates:
                    header = entries
                continue
            drafts += self._drafts(entries, header)
        for name, (words, reason) in VAGUE.items():
            if any(t.role == "name_or_date" and name == "date" or t.role in ("", "not_done") and any(v in words or without_al(v) in words for v in variants(t.norm))
                   for s in sentences for t in s):
                for d in drafts:
                    if d.issues.get(name) == NOT_MENTIONED[name]:
                        d.issues[name] = reason
        return drafts

    # ------------------------------------------------------------ labels
    def _label(self, tokens):
        for i, t in enumerate(tokens):
            if t.role or t.type != "word":
                continue
            bare = t.norm[1:] if t.norm.startswith("و") and t.norm not in STARTS_WITH_WAW else t.norm
            for role, words in (("spent", SPENT), ("received", RECEIVED), ("client_paid", CLIENT_PAID), ("took", TOOK), ("not_done", NOT_DONE)):
                if t.norm in words or bare in words:
                    t.role = role
            if t.role == "client_paid" and bare == "حول" and i + 1 < len(tokens) and tokens[i + 1].norm == "لي":
                t.role, tokens[i + 1].role = "received", "received"
            if t.role:
                continue
            if _is(t, WALLET):
                t.role = "method:other"
            elif _is(t, CASH):
                t.role = "method:other" if i and tokens[i - 1].role == "method:other" else "method:cash"
            elif _is(t, BANK):
                t.role = "method:bank"
            elif _is(t, CHEQUE):
                t.role = "method:cheque"
            elif kind := next((TYPES[f] for v in variants(t.norm) if (f := without_al(v)) in TYPES), None):
                t.role = f"type:{kind}"
            elif bare == "اخر" and i + 1 < len(tokens) and tokens[i + 1].norm == "دفعه":
                t.role = "type:final"

    def _label_keywords(self, tokens):
        for i in range(len(tokens)):
            for size in range(min(self.longest, len(tokens) - i), 0, -1):
                part = tokens[i:i + size]
                if any(t.role or t.type != "word" for t in part):
                    continue
                rest = tuple(without_al(t.norm) for t in part[1:])
                found = next((self.keywords[k] for v in variants(part[0].norm) if (k := (without_al(v), *rest)) in self.keywords), None)
                if found:
                    for t in part:
                        t.role, t.item = f"cat:{found[0]}", found[1]
                    break

    def _join_things(self, tokens):
        """In "مصنعية السيراميك" or "تكسير السيراميك" the first word decides; words joined with و stay separate.

        "خامات للنقاش" and "أسمنت لتركيب البورسلين" say what it is for: the kind comes from the first word, but two
        different items stay two, and the engineer chooses.
        """
        head = None
        for t in tokens:
            if t.role.startswith("cat:"):
                own = (t.role[4:], t.item)
                if head is None or self._joined(t):
                    head = own
                    continue
                purpose = t.norm.startswith("ل") and (without_al(t.norm),) not in self.keywords
                if head[0]:
                    t.role = "cat:"
                if head[1] and not purpose:
                    t.item = None
                head = (head[0] or own[0], head[1] or own[1])
            elif t.role or not {without_al(v) for v in variants(t.norm)} & LINKS or self._joined(t):
                head = None

    # ------------------------------------------------------------ dates
    def _past(self, day, month=None, year=None):
        """The latest such date that is not in the future, or None if there is none."""
        try:
            if year:
                d = date(year + 2000 if year < 100 else year, month, day)
                return d if d <= self.today else None
            if month:
                d = date(self.today.year, month, day)
                return d if d <= self.today else date(self.today.year - 1, month, day)
            d = self.today.replace(day=day)
            return d if d <= self.today else (self.today.replace(day=1) - timedelta(days=1)).replace(day=day)
        except ValueError:
            return None

    def _label_dates(self, tokens):
        """Marks date words and returns [(index, date or None)]."""
        found = []

        def mark(a, b, value):
            for t in tokens[a:b]:
                t.role = "date"
            found.append((a, value))

        def norm(i):
            return tokens[i].norm if 0 <= i < len(tokens) else ""

        for i, t in enumerate(tokens):
            if t.role:
                continue
            w = t.norm[1:] if t.norm.startswith("و") and len(t.norm) > 4 else t.norm
            if t.type == "date":
                parts = [int(x) for x in t.norm.replace("-", "/").split("/")]
                mark(i, i + 1, self._past(*parts))
            elif w in ("النهارده", "انهارده", "نهارده", "اليوم"):
                mark(i, i + 1, self.today)
            elif w == "اول" and norm(i + 1) in ("امبارح", "مبارح", "امس"):
                mark(i, i + 2, self.today - timedelta(days=2))
            elif w == "اولمبارح":
                mark(i, i + 1, self.today - timedelta(days=2))
            elif w in ("امبارح", "مبارح", "امس"):
                mark(i, i + 1, self.today - timedelta(days=1))
            elif w == "من" and norm(i + 1) == "يومين":
                mark(i, i + 2, self.today - timedelta(days=2))
            elif w == "من" and norm(i + 1) == "اسبوع":
                mark(i, i + 2, self.today - timedelta(days=7))
            elif w == "من" and norm(i + 2) in ("ايام", "يوم"):
                n = int(norm(i + 1)) if norm(i + 1).isdigit() else {**ONES, **SHORT}.get(norm(i + 1))
                if n and n < 366:
                    mark(i, i + 3, self.today - timedelta(days=n))
            elif w == "يوم" and norm(i + 1) in DAYS:
                back = (self.today.weekday() - DAYS[norm(i + 1)]) % 7
                end = i + 4 if norm(i + 2) == "اللي" and norm(i + 3) == "فات" else i + 2
                mark(i, end, self.today - timedelta(days=back or 7) if back or end == i + 4 else None)
            elif t.type == "num" and norm(i + 1) in MONTHS and self.names.has_sequence(t.norm, norm(i + 1)):
                # "6 أكتوبر" is a date and also a project: after "شقة" it is the name, otherwise ask
                if not (i and self.names.place_of(tokens[i - 1])):
                    t.role = tokens[i + 1].role = "name_or_date"
            elif t.type == "num" and norm(i + 1) in MONTHS and t.norm.isdigit():
                year = int(norm(i + 2)) if norm(i + 2).isdigit() and len(norm(i + 2)) == 4 and norm(i + 2).startswith("20") else None
                a = i - 1 if norm(i - 1) == "يوم" else i
                mark(a, i + (3 if year else 2), self._past(int(t.norm), MONTHS[norm(i + 1)], year))
            elif w == "يوم" and norm(i + 1).isdigit() and 1 <= int(norm(i + 1)) <= 31 and norm(i + 2) not in CURRENCY | {"الف", "الاف", "تلاف"} | set(MONTHS):
                mark(i, i + 2, self._past(int(norm(i + 1))))
        return found

    # ------------------------------------------------------------ amounts
    def _numbers(self, tokens):
        """The amounts in the text. Quantities, floor numbers, phones and percentages are left out."""
        def unit_at(j):
            return j < len(tokens) and tokens[j].type == "word" and tokens[j].role != "date" and _is(tokens[j], UNITS) and not tokens[j].norm.startswith("لل")

        found, i = [], 0
        while i < len(tokens):
            n = None if tokens[i].role else read_number(tokens, i, unit_at)
            if not n:
                i += 1
                continue
            before = tokens[n.start - 1] if n.start else None
            after = tokens[n.end] if n.end < len(tokens) else None
            digits = tokens[n.start].norm
            clear = n.money or n.by or not n.word
            skip = (
                (tokens[n.start].type == "num" and digits.startswith("01") and len(digits) == 11)
                or (after and (after.type == "pct" or after.norm in ("بالميه", "بالمايه")))
                or (after and after.norm == "في" and n.end + 1 < len(tokens) and tokens[n.end + 1].norm in ("الميه", "المايه"))
                or (not n.money and unit_at(n.end) and not (after.role.startswith("cat:") and (n.value or 0) > 20))
                or (not n.money and before and not before.role and _is(before, {*NUMBERED, *("ال" + w for w in NUMBERED)}) and (n.value or 0) < 1000)
                or (n.word in ("one", "teen") and not clear)
                # "مواسير مية": here مية is water, not one hundred
                or (n.word == "hundred" and not clear and before and not n.joined and before.role not in ("spent", "received"))
            )
            if skip:
                for t in tokens[n.start:n.end]:
                    t.role = t.role or "quantity"
            else:
                if n.value is not None and n.value < 100 and not n.money and not n.by and after and after.type == "word" \
                        and not after.role and not after.norm.startswith(("ل", "و")) and after.norm not in STOP:
                    n.value, n.issue = None, "الرقم مش واضح إنه مبلغ. اكتب المبلغ."
                found.append(n)
            i = n.end
        # "5 أبواب بـ 4000": the first number counts things, the second is the price
        kept = []
        for k, n in enumerate(found):
            nxt = found[k + 1] if k + 1 < len(found) else None
            between = tokens[n.end:nxt.start] if nxt else []
            if nxt and nxt.by and not nxt.joined and not n.money and not n.by and between and not any(
                    t.type == "sep" or t.role in ("spent", "received") or self._joined(t) for t in between):
                for t in tokens[n.start:n.end]:
                    t.role = "quantity"
            else:
                kept.append(n)
        for n in kept:
            for t in tokens[n.start:n.end]:
                t.role = "amount"
        return kept

    # ------------------------------------------------------------ one entry per amount
    def _joined(self, token):
        """Does the word start with a separate و ("وسباك") rather than being spelled with one ("ورق")?"""
        w = token.norm
        if token.type != "word" or not w.startswith("و"):
            return False
        return w == "و" or (len(w) > 2 and without_al(w) not in STARTS_WITH_WAW and (without_al(w),) not in self.keywords and w not in self.names.words)

    def _cut(self, tokens, left, right):
        """Index where the entry of amount `right` begins, somewhere after amount `left`."""
        gap = range(left.end, right.start)
        verbs = [i for i in gap if tokens[i].role in ("spent", "received", "took", "not_done")]
        if verbs:
            return verbs[0]
        summary = [i for i in gap if self._is_summary(tokens, i)]
        if summary:  # "... المجموع 4700" is not one more expense
            return summary[0]
        if right.joined:
            return right.start
        starts = [i for i in gap if self._joined(tokens[i])]
        item_first = any(t.role.startswith("cat:") for t in tokens[self._segment_start:left.start])
        commas = [i for i in gap if tokens[i].type == "sep"]
        if commas and not (item_first and starts and starts[0] < commas[-1]):
            return commas[-1] + 1
        if starts:
            return starts[0] if item_first else starts[-1]
        return left.end if item_first else right.start

    def _entries(self, tokens):
        self._label(tokens)
        dates = self._label_dates(tokens)
        self._label_keywords(tokens)
        for i, t in enumerate(tokens):  # a trade that is really part of a project's name keeps the name
            if t.role.startswith("cat:") and i and self.names.place_of(tokens[i - 1]) and self.names.is_name(t):
                t.role, t.item = "", None
        self._join_things(tokens)
        numbers = self._numbers(tokens)
        self._segment_start, cuts = 0, [0]
        for left, right in zip(numbers, numbers[1:]):
            self._segment_start = self._cut(tokens, left, right)
            cuts.append(self._segment_start)
        # Verbs with no amount of their own ("... ودفعت للسباك") still become an entry, so nothing is dropped silently.
        spans = []
        for k, a in enumerate(cuts):
            b, n = (cuts[k + 1] if k + 1 < len(cuts) else len(tokens)), numbers[k] if numbers else None
            verbs = [i for i in range(a, b) if tokens[i].role in ("spent", "received")]
            extra = [v for v in verbs[1:] if n and v > n.start]
            lone = next((v for v in verbs[1:] if n and v <= n.start and self._has_thing(tokens[a:v]) and self._has_thing(tokens[v:b])), None)
            if lone:
                spans.append((a, lone, None))
                a = lone
            spans.append((a, extra[0] if extra else b, n))
            if extra:
                spans.append((extra[0], b, None))
        entries = []
        for a, b, n in spans:
            e = Entry(tokens[a:b], n, dates=[d for i, d in dates if a <= i < b])
            self._set_kind(e, entries[-1] if entries else None)
            self._find_projects(e)
            self._settle_kind(e)
            entries.append(e)
        return entries

    def _categories(self, tokens):
        return {t.role[4:] for t in tokens if t.role.startswith("cat:")} - {""}

    def _has_thing(self, tokens):
        return any(t.role.startswith("cat:") for t in tokens)

    # ------------------------------------------------------------ expense or payment
    def _set_kind(self, e, previous):
        roles = [t.role for t in e.tokens]
        e.own_verb = any(r in ("spent", "received", "took", "client_paid", "not_done") for r in roles)
        if "spent" in roles and "received" not in roles:
            e.kind = "expense"
        elif "received" in roles and "spent" not in roles:
            e.kind = "payment"
        elif not e.own_verb:
            e.kind = previous.kind if previous else ("expense" if self._has_thing(e.tokens) else "")
        if not e.own_verb and previous and "kind" in previous.issues:
            e.kind = ""

    def _settle_kind(self, e):
        roles = [t.role for t in e.tokens]
        clients = [i for i, t in enumerate(e.tokens) if t.role == "client"]
        customers = [i for i, t in enumerate(e.tokens) if self._is_customer(e.tokens, i)]
        things = self._has_thing(e.tokens)
        if any(r in ("took", "client_paid") for r in roles) and not e.kind and (clients or customers and not things):
            e.kind = "payment"
        if not e.kind and not things and self._says_payment(e.tokens, roles, clients + customers):
            e.kind = "payment"
        if e.kind == "payment":
            for i in customers:
                e.tokens[i].role = "client"
            clients += customers
        # "مدام هالة دفعت": she paid, or I paid? Same spelling.
        if any(t.norm == "دفعت" and i and i - 1 in clients for i, t in enumerate(e.tokens)):
            e.kind, e.issues["kind"] = "", "مش واضح مين اللي دفع. اختار مصروف ولا دفعة."
        if e.kind == "payment" and self._has_thing(e.tokens) and not clients and not e.mentions:
            e.kind, e.issues["kind"] = "", "الجملة فيها استلام وفيها خامات أو شغل. اختار مصروف ولا دفعة."
        if "not_done" in roles:
            e.kind, e.issues["kind"] = "", "الجملة مش واضح إنها مصروف أو دفعة حصلت فعلًا. راجعها."
        n_at = next((i for i, t in enumerate(e.tokens) if t.role == "amount"), len(e.tokens))
        if any(self._is_summary(e.tokens, i) for i in range(max(0, n_at - 3), n_at)):
            e.kind, e.issues["kind"] = "", "الرقم ده ممكن يكون إجمالي أو باقي، مش حركة جديدة. راجعه أو استبعده."

    @staticmethod
    def _is_customer(tokens, i):
        word = without_al(tokens[i].norm.removeprefix("و"))
        after = next((t for t in tokens[i + 1:] if without_al(t.norm) not in SKIP), None)
        return not tokens[i].role and (word in CUSTOMER or word in OWNER and after is not None and after.role == "project")

    @staticmethod
    def _says_payment(tokens, roles, clients):
        """"خدت 5000 من شقة المتميز", "خدت دفعة لشقة المتميز" and "دفعة من العميل", with no trade or material named."""
        def comes_from(i):
            return i > 0 and tokens[i - 1].norm.removeprefix("و") == "من"

        called = any(t.norm.removeprefix("و") == "دفعه" or t.role.startswith("type:") for t in tokens)
        projects = [i for i, r in enumerate(roles) if r == "project"]
        if "took" in roles:
            return bool(projects) and (called or any(map(comes_from, projects)))
        return called and any(map(comes_from, clients)) and not {"spent", "client_paid", "not_done"} & set(roles)

    @staticmethod
    def _is_summary(tokens, i):
        """"الباقي 20 ألف" is not an entry, but "باقي حساب النقاش" is a normal expense."""
        word = tokens[i].norm.removeprefix("و")
        settles = word == "باقي" and any(t.norm == "حساب" for t in tokens[i + 1:i + 3])
        return word in NOT_AN_ENTRY and not settles

    # ------------------------------------------------------------ project
    def _phrase(self, tokens, i):
        """The words of a name starting at i, up to the first word that clearly is something else."""
        out = []
        while i < len(tokens):
            t = tokens[i]
            if without_al(t.norm) in SKIP or (without_al(t.norm) in TITLES and not out):
                i += 1
                continue
            known = self.names.is_name(t)
            numbered = t.type == "num" and t.role == "quantity" and (known or not out)  # شقة 5
            if (t.role and not numbered) or t.type not in ("word", "num") or t.norm in STOP or (self._joined(t) and not known):
                break
            if out and not known and t.norm[:1] in ("ل", "ب"):
                break
            out.append(t)
            i += 1
        return out, i

    def _find_projects(self, e):
        tokens, i = e.tokens, 0
        while i < len(tokens):
            t, start = tokens[i], i
            i += 1
            if t.role == "name_or_date":
                e.mentions.append(self.names.sequence(t, tokens[i]))
                i += 1
                continue
            if t.role or t.type != "word":
                continue
            forms = {without_al(v) for v in variants(t.norm)}
            mention, role = None, "project"
            place = self.names.place_of(t)
            if place:
                phrase, end = self._phrase(tokens, i)
                if phrase:
                    mention, i = self.names.by_phrase(phrase, place), end
                t.role = "project"
            elif forms & CREW:
                _, i = self._phrase(tokens, i)
            elif forms & TITLES or (t.norm in ("من", "عند") and e.kind != "expense") or t.norm == "عند":
                phrase, end = self._phrase(tokens, i)
                worker = end < len(tokens) and tokens[end].role.startswith("cat:") and not self._joined(tokens[end])
                if phrase and not worker and not self.names.place_of(phrase[0]):
                    m = self.names.by_phrase(phrase, clients_only=True)
                    if m.ids and not m.unknown:
                        mention, role, i = m, "client", end
                    elif not (r := self.names.run_at(tokens, i, len(tokens))) and e.kind == "payment":
                        mention, i = m, end
                    elif r:
                        mention, i = r
            else:
                run = self.names.run_at(tokens, start, len(tokens))
                if run:
                    mention, i = run
                else:  # a client's full name, or the first name in front of "دفع"
                    phrase, end = self._phrase(tokens, start)
                    paid = end < len(tokens) and tokens[end].role == "client_paid"
                    for size in range(len(phrase), 0 if paid else 1, -1):
                        m = self.names.by_phrase(phrase[:size], clients_only=True)
                        if m.ids and phrase[0] is t:
                            mention, role, i = m, "project" if m.unknown else "client", start + size
                            break
            if mention:
                e.mentions.append(mention)
                for x in tokens[start:i]:
                    x.role = role if x.role in ("", "quantity") else x.role

    @staticmethod
    def _merge(mentions):
        """Several mentions in one entry: they must agree on one project."""
        known = [m.ids for m in mentions if m.ids]
        unknown = next((m.unknown for m in mentions if m.unknown), "")
        if not known:
            return Mention(set(), unknown)
        common = set.intersection(*known)
        return Mention(common or set.union(*known), unknown or ("" if common else "?"))

    # ------------------------------------------------------------ drafts
    def _drafts(self, entries, header):
        with_project = [e for e in entries if e.mentions]
        with_date = [e for e in entries if e.dates]
        drafts = []
        for e in entries:
            d = Draft(kind=e.kind, issues=dict(e.issues))
            if e.number:
                d.amount = e.number.value and e.number.value.quantize(CENT)
                if e.number.issue:
                    d.issues["amount"] = e.number.issue
                elif any(t.type == "pct" or t.norm in ("بالميه", "بالمايه", "الميه") for t in e.tokens):
                    d.amount, d.issues["amount"] = None, "فيه نسبة مئوية في الكلام. اكتب المبلغ النهائي."

            sources = [e] if e.mentions else with_project or [h for h in header if h.mentions]
            m = self._merge([x for s in sources for x in s.mentions])
            borrowed = sources and sources[0] is not e and sources[0] not in header
            unsure = borrowed and (len({frozenset(self._merge(s.mentions).ids) for s in sources}) > 1 or any(s.kind != e.kind for s in sources))
            if len(m.ids) == 1 and not m.unknown and not unsure:
                d.project = next(iter(m.ids))
            elif sources:
                d.project_options = sorted(set().union(*(x.ids for s in sources for x in s.mentions)))
                if unsure:
                    d.issues["project"] = "مش واضح المبلغ ده على أنهي مشروع. اختار."
                elif m.unknown and m.unknown != "?":
                    d.issues["project"] = f"«{m.unknown}» مش موجود في المشروعات أو العملاء. اختار المشروع." if not d.project_options \
                        else f"«{m.unknown}» مش مطابق بالظبط لاسم مشروع أو عميل. اختار الاسم القريب بس لو هو المقصود."
                else:
                    d.issues["project"] = "فيه أكتر من مشروع ممكن. اختار."

            dates = e.dates or [x for s in with_date for x in s.dates] or [x for h in header for x in h.dates]
            if dates:
                if len(set(dates)) == 1 and dates[0]:
                    d.date = dates[0]
                else:
                    d.issues["date"] = "التاريخ مش واضح. اختاره."

            methods = {t.role[7:] for t in e.tokens if t.role.startswith("method:")}
            if len(methods) == 1:
                d.method = methods.pop()
            elif methods:
                d.issues["method"] = "مذكور أكتر من طريقة دفع. اختار."

            if d.kind != "payment":
                cats = self._categories(e.tokens)
                if len(cats) == 1:
                    d.category = cats.pop()
                elif cats:
                    d.issues["category"] = "الكلام فيه أكتر من نوع. اختار."
                items = {t.item for t in e.tokens if t.item}
                if len(items) == 1:
                    d.item = items.pop()
                elif items:
                    d.issues["item"] = "الكلام فيه أكتر من بند. اختار."
            if d.kind != "expense":
                types = {t.role[5:] for t in e.tokens if t.role.startswith("type:")}
                if len(types) == 1:
                    d.payment_type = types.pop()
                elif types:
                    d.issues["payment_type"] = "مذكور أكتر من نوع دفعة. اختار."
            d.description = self._describe(e)

            for name in ("kind", "amount", "project", "date", "method"):
                if getattr(d, name) in ("", None):
                    d.issues.setdefault(name, NEEDED[name])
            if d.kind != "payment" and not d.category:
                d.issues.setdefault("category", NEEDED["category"])
            if d.kind != "payment" and not d.item:
                d.issues.setdefault("item", NEEDED["item"])
            if d.kind != "expense" and not d.payment_type:
                d.issues.setdefault("payment_type", NEEDED["payment_type"])
            drafts.append(d)
        return drafts

    def _describe(self, e):
        """What is left after the amount, project, date and verbs: the item itself, in the engineer's words."""
        words = []
        for t in e.tokens:
            kept = t.role.startswith("cat:") or t.role == "quantity" or (t.role.startswith("type:") and e.kind == "expense")  # عربون الألوميتال
            if t.type in ("sep", "pct") or (t.role and not kept):
                continue
            words.append(t.text)
        while words and normalize(words[0]) in FILLER:
            words.pop(0)
        while words and normalize(words[-1]) in FILLER:
            words.pop()
        if not words:
            return ""
        first = words[0]
        if self._joined(tokenize(first)[0]) and len(first) > 3:
            first = first[1:]
        if first.startswith("لل") and len(first) > 4:
            first = "ال" + first[2:]
        words[0] = first
        return " ".join(words)[:200]

