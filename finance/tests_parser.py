from datetime import date
from decimal import Decimal

from django.test import SimpleTestCase, override_settings

from .parsing import EntryParser, ParseContext, ProjectName, get_parser
from .parsing.defaults import DEFAULT_KEYWORDS
from .parsing.numbers import read_number
from .parsing.text import keyword_key, tokenize

TODAY = date(2026, 12, 26)  # a Saturday
TAGAMOA, ZAYED, HELIO, WAHA = 1, 2, 3, 4
PROJECTS = [ProjectName(TAGAMOA, "شقة التجمع الخامس", "كريم منصور"), ProjectName(ZAYED, "دوبلكس الشيخ زايد", "هالة السيد"),
            ProjectName(HELIO, "بنتهاوس هليوبوليس", "أ. أحمد سامي"), ProjectName(WAHA, "واحة المهندسين", "محمود فتحي")]
FIRST, SECOND = 11, 12
SIMILAR = PROJECTS[1:] + [ProjectName(FIRST, "فيلا التجمع الأول", "سمير علي"), ProjectName(SECOND, "شقة التجمع الخامس", "كريم منصور")]
KEYWORDS = {keyword_key(w): c for c, words in DEFAULT_KEYWORDS.items() for w in words}
E, P = "expense", "payment"
YESTERDAY = date(2026, 12, 25)

# sentence → one dict per expected entry. Any field not listed must be empty, so guesses fail the test.
SENTENCES = [
    # several entries
    ("صرفت 3500 جنيه أسمنت ورمل لشقة التجمع و1200 للسباك",
     [dict(kind=E, amount=3500, project=TAGAMOA, category="materials", description="أسمنت ورمل"),
      dict(kind=E, amount=1200, project=TAGAMOA, category="labor", description="السباك")]),
    ("أسمنت بـ 3500 وسباك وكهربائي بـ 1200 لهليوبوليس",
     [dict(kind=E, amount=3500, project=HELIO, category="materials", description="أسمنت"),
      dict(kind=E, amount=1200, project=HELIO, category="labor", description="سباك وكهربائي")]),
    ("صرفت 500 نقل، 300 بوفيه، و1000 رمل",
     [dict(kind=E, amount=500, category="transport", description="نقل"), dict(kind=E, amount=300, category="other", description="بوفيه"),
      dict(kind=E, amount=1000, category="materials", description="رمل")]),
    ("دفعت للسباك 1200 وللنجار 800",
     [dict(kind=E, amount=1200, category="labor", description="السباك"), dict(kind=E, amount=800, category="labor", description="النجار")]),
    ("اشتريت 5 أبواب ب 4000 و3 شبابيك بـ 2,500 للشيخ زايد",
     [dict(kind=E, amount=4000, project=ZAYED, category="materials", description="5 أبواب"),
      dict(kind=E, amount=2500, project=ZAYED, category="materials", description="3 شبابيك")]),
    ("شقة التجمع الخامس:\nأسمنت 3500\nسباك 1200",
     [dict(kind=E, amount=3500, project=TAGAMOA, category="materials", description="أسمنت"),
      dict(kind=E, amount=1200, project=TAGAMOA, category="labor", description="سباك")]),
    ("النهاردة صرفت 500 نقل وامبارح 300 بوفيه",
     [dict(kind=E, amount=500, category="transport", date=TODAY, description="نقل"),
      dict(kind=E, amount=300, category="other", date=YESTERDAY, description="بوفيه")]),
    ("دفعت 500 نقل ودفعت للسباك",
     [dict(kind=E, amount=500, category="transport", description="نقل"), dict(kind=E, category="labor", description="السباك")]),
    # spoken numbers and Arabic digits
    ("دفعت تلات تلاف ونص للكهربائي في الشيخ زايد امبارح",
     [dict(kind=E, amount=3500, project=ZAYED, category="labor", date=YESTERDAY, description="الكهربائي")]),
    ("دفعت ألف إلا ربع نقل و٣٬٥٠٠٫٥٠ سيراميك في مشروع الشيخ زايد",
     [dict(kind=E, amount=750, project=ZAYED, category="transport", description="نقل"),
      dict(kind=E, amount="3500.50", project=ZAYED, category="materials", description="سيراميك")]),
    ("خمسة وعشرين ألف وخمسمية رخام لشقة كريم منصور", [dict(kind=E, amount=25500, project=TAGAMOA, category="materials", description="رخام")]),
    ("دفعت ١٢٠٠ للنقاش في واحه المهندسين و٣٠٠ مشال",
     [dict(kind=E, amount=1200, project=WAHA, category="labor", description="النقاش"),
      dict(kind=E, amount=300, project=WAHA, category="transport", description="مشال")]),
    ("صرفت 250 جنيه و50 قرش مسامير", [dict(kind=E, amount="250.50", category="materials", description="مسامير")]),
    ("دفعت 2.5 ألف نقل", [dict(kind=E, amount=2500, category="transport", description="نقل")]),
    # payments
    ("استلمت 50 ألف من أستاذ أحمد", [dict(kind=P, amount=50000, project=HELIO)]),
    ("استلمت خمسين ألف كاش من مدام هالة مقدم النهاردة",
     [dict(kind=P, amount=50000, project=ZAYED, method="cash", payment_type="deposit", date=TODAY)]),
    ("استلمت من هالة السيد 100 ألف شيك قسط يوم 20/12",
     [dict(kind=P, amount=100000, project=ZAYED, method="cheque", payment_type="installment", date=date(2026, 12, 20))]),
    ("أستاذ كريم دفع 20 ألف تحويل امبارح", [dict(kind=P, amount=20000, project=TAGAMOA, method="bank", date=YESTERDAY)]),
    ("محمود فتحي حول 15 ألف", [dict(kind=P, amount=15000, project=WAHA)]),
    # the client without a name, only the project
    ("خدت دفعه من عميل شقه التجمع", [dict(kind=P, project=TAGAMOA)]),
    ("خدت دفعة 5000 من عميل شقة التجمع", [dict(kind=P, amount=5000, project=TAGAMOA)]),
    ("أخدت 5000 من العميل بتاع شقة التجمع", [dict(kind=P, amount=5000, project=TAGAMOA)]),
    ("خدت 5000 من صاحب شقة التجمع كاش", [dict(kind=P, amount=5000, project=TAGAMOA, method="cash")]),
    ("خدت 5000 من شقة التجمع", [dict(kind=P, amount=5000, project=TAGAMOA)]),
    ("خدنا قسط 5000 لشقة التجمع", [dict(kind=P, amount=5000, project=TAGAMOA, payment_type="installment")]),
    ("دفعة من عميل شقة التجمع 5000", [dict(kind=P, amount=5000, project=TAGAMOA)]),
    ("العميل دفع 5000 شقة التجمع", [dict(kind=P, amount=5000, project=TAGAMOA)]),
    ("عميل شقة التجمع سلمني 5000", [dict(kind=P, amount=5000, project=TAGAMOA)]),
    # not the client's money, or not clear
    ("خدت 500 من السباك لشقة التجمع", [dict(amount=500, project=TAGAMOA, category="labor", description="السباك")]),
    ("خدت رمل ب 500 لشقة التجمع", [dict(amount=500, project=TAGAMOA, category="materials", description="رمل")]),
    ("العميل دفع للسباك 500 شقة التجمع", [dict(amount=500, project=TAGAMOA, category="labor", description="العميل للسباك")]),
    ("دفعت 5000 لعميل شقة التجمع", [dict(kind=E, amount=5000, project=TAGAMOA, description="لعميل")]),
    # missing or unknown project
    ("صرفت 1500 أسمنت", [dict(kind=E, amount=1500, category="materials", description="أسمنت")]),
    ("صرفت 500 نقل لشقة مدينتي", [dict(kind=E, amount=500, category="transport", description="نقل")]),
    ("اشتريت 5 شكاير أسمنت بـ 1000 لشقة التجمع التالت", [dict(kind=E, amount=1000, category="materials", description="5 شكاير أسمنت")]),
    ("صرفت 700 رمل للتجمع التالت", [dict(kind=E, amount=700, category="materials", description="رمل")]),
    ("صرفت 4000 حديد لمشروع الشيخ زايد الجديد", [dict(kind=E, amount=4000, category="materials", description="حديد")]),
    ("استلمت 40000 من أستاذ سمير", [dict(kind=P, amount=40000)]),
    # a worker who shares a client's first name is not the client
    ("صرفت 1200 لمحمود السباك", [dict(kind=E, amount=1200, category="labor", description="لمحمود السباك")]),
    ("دفعت للأسطى محمود 600 مصنعية", [dict(kind=E, amount=600, category="labor", description="الأسطى محمود مصنعية")]),
    # one project per entry; the one in between is unclear
    ("صرفت 3500 أسمنت للشيخ زايد واستلمت 50 ألف",
     [dict(kind=E, amount=3500, project=ZAYED, category="materials", description="أسمنت"), dict(kind=P, amount=50000, project_options=[ZAYED])]),
    ("صرفت 1000 رمل للتجمع والشيخ زايد",
     [dict(kind=E, amount=1000, category="materials", description="رمل", project_options=[TAGAMOA, ZAYED])]),
    # relative and written dates
    ("من يومين جبت سلك ب 900", [dict(kind=E, amount=900, category="materials", date=date(2026, 12, 24), description="سلك")]),
    ("صرفت 500 نقل أول امبارح", [dict(kind=E, amount=500, category="transport", date=date(2026, 12, 24), description="نقل")]),
    ("صرفت 500 نقل يوم الخميس", [dict(kind=E, amount=500, category="transport", date=date(2026, 12, 24), description="نقل")]),
    ("صرفت 500 نقل يوم السبت", [dict(kind=E, amount=500, category="transport", description="نقل")]),  # today is Saturday: which one?
    ("صرفت 500 نقل يوم 30", [dict(kind=E, amount=500, category="transport", date=date(2026, 11, 30), description="نقل")]),
    ("صرفت 500 نقل 3 يناير", [dict(kind=E, amount=500, category="transport", date=date(2026, 1, 3), description="نقل")]),
    ("صرفت 500 نقل 15/12/2027", [dict(kind=E, amount=500, category="transport", description="نقل")]),  # in the future
    # unclear: left empty
    ("مدام هالة دفعت 20 ألف", [dict(amount=20000, project=ZAYED)]),
    ("هدفع بكره 5000 للنجار", [dict(amount=5000, category="labor", description="النجار")]),
    ("صرفت 3500 أسمنت و1200 سباك المجموع 4700",
     [dict(kind=E, amount=3500, category="materials", description="أسمنت"), dict(kind=E, amount=1200, category="labor", description="سباك"),
      dict(amount=4700, description="المجموع")]),
    ("صرفت 3.500 أسمنت", [dict(kind=E, category="materials", description="أسمنت")]),
    ("صرفت 100 دولار خامات", [dict(kind=E, category="materials", description="خامات")]),
    ("صرفت 1500 جنيه نجف", [dict(kind=E, amount=1500, description="نجف")]),
    ("صرفت 750 على أدوات صحية وعدة", [dict(kind=E, amount=750, description="أدوات صحية وعدة")]),
    ("دفعت 900 يومية 3 عمال فودافون كاش", [dict(kind=E, amount=900, category="labor", method="other", description="يومية 3 عمال")]),
]
EMPTY = dict(kind="", amount=None, project=None, project_options=[], category="", payment_type="", date=None, method="", description="")


def parse(text, projects=PROJECTS):
    return get_parser().parse(text, ParseContext(TODAY, projects, KEYWORDS))


class SentenceTests(SimpleTestCase):
    maxDiff = None

    def test_sentences(self):
        self.assertGreaterEqual(len(SENTENCES), 25)
        for text, expected in SENTENCES:
            with self.subTest(text):
                want = [{**EMPTY, **e, "amount": Decimal(e["amount"]) if "amount" in e else None} for e in expected]
                self.assertEqual([{k: getattr(d, k) for k in EMPTY} for d in parse(text)], want)

    def test_every_empty_field_has_a_reason(self):
        for text, _ in SENTENCES:
            for d in parse(text):
                needed = ["kind", "amount", "project", "date", "method"]
                needed += ["category"] if d.kind != P else []
                needed += ["payment_type"] if d.kind != E else []
                for name in needed:
                    self.assertEqual(getattr(d, name) in ("", None), name in d.issues, f"{text}: {name}")

    def test_nothing_understood(self):
        for text in ("أهلا", "", "   ", "؟؟!", "شقة التجمع الخامس"):
            self.assertEqual(parse(text), [], text)

    def test_odd_input_does_not_crash(self):
        for text in ("و", "ب", "بـ", "ألف و", "إلا ربع", "0", "صرفت 0", "99999999999999999", "1/1/1/1", "31/2", "يوم 45 صرفت 5", "من", "شقة",
                     "😀 صرفت 50 😀", "<b>500</b>", "ونص ونص", "3,50", "صرفت " * 200, "ميه ميه ميه", "دفعت 01001234567"):
            parse(text)


class ProjectChoiceTests(SimpleTestCase):
    def test_similar_names_are_offered(self):
        for text in ("صرفت 500 نقل لشقة التجمع", "صرفت 500 نقل للتجمع", "صرفت 500 نقل في مشروع التجمع"):
            d, = parse(text, SIMILAR)
            self.assertIsNone(d.project, text)
            self.assertEqual(d.project_options, [FIRST, SECOND], text)

    def test_the_full_name_is_clear(self):
        self.assertEqual(parse("صرفت 500 نقل لشقة التجمع الخامس", SIMILAR)[0].project, SECOND)
        self.assertEqual(parse("صرفت 500 نقل للتجمع الأول", SIMILAR)[0].project, FIRST)

    def test_name_contained_in_a_longer_name_is_offered(self):
        projects = [ProjectName(1, "شقة التجمع", "أ"), ProjectName(2, "شقة التجمع الخامس", "ب")]
        self.assertEqual(parse("صرفت 500 نقل لشقة التجمع", projects)[0].project_options, [1, 2])

    def test_client_with_two_projects(self):
        projects = [ProjectName(1, "شقة المعادي", "كريم منصور"), ProjectName(2, "فيلا أكتوبر", "كريم منصور")]
        d, = parse("استلمت 5000 من كريم منصور", projects)
        self.assertEqual((d.project, d.project_options), (None, [1, 2]))

    def test_unknown_name_is_never_replaced_by_the_nearest(self):
        d, = parse("صرفت 500 نقل لشقة التجمع التالت")
        self.assertEqual((d.project, d.project_options), (None, []))
        self.assertIn("التجمع التالت", d.issues["project"])
        d, = parse("صرفت 500 نقل لبنتهاوس هليوبولس")  # one letter off: suggested, not chosen
        self.assertEqual((d.project, d.project_options), (None, [HELIO]))
        d, = parse("صرفت 500 نقل لشقة الشيخ زايد")  # it is a duplex
        self.assertEqual((d.project, d.project_options), (None, [ZAYED]))

    def test_client_saved_in_english_letters(self):
        projects = PROJECTS + [ProjectName(5, "فيلا الرحاب", "Ahmed Hassan"), ProjectName(6, "شقة الشروق", "Sherif Khaled")]
        for text in ("استلمت 5000 من احمد حسن", "استلمت 5000 من أستاذ أحمد حسن", "صرفت 5000 نقل لشقة احمد حسن", "احمد حسن دفع 5000",
                     "صرفت 5000 نقل لأحمد حسن"):
            d, = parse(text, projects)
            self.assertEqual((d.project, d.project_options, d.amount), (None, [5], 5000), text)  # offered, never chosen
        self.assertEqual(parse("استلمت 5000 من شريف خالد", projects)[0].project_options, [6])
        self.assertEqual(parse("استلمت 5000 من احمد سعيد", projects)[0].project_options, [])
        self.assertEqual(parse("استلمت 5000 من Ahmed Hassan", projects)[0].project, 5)
        self.assertEqual(parse("استلمت 5000 من أحمد سامي", projects)[0].project, HELIO)  # an exact Arabic name still wins

    def test_project_named_like_a_date(self):
        projects = PROJECTS + [ProjectName(5, "شقة 6 أكتوبر", "شريف وهبة")]
        d, = parse("صرفت 500 نقل لشقة ٦ اكتوبر امبارح", projects)
        self.assertEqual((d.project, d.amount, d.date, d.description), (5, 500, YESTERDAY, "نقل"))
        d, = parse("صرفت 500 رمل في 6 أكتوبر", projects)  # the place or the day?
        self.assertEqual((d.project, d.project_options, d.date), (None, [5], None))
        self.assertEqual(parse("صرفت 500 رمل 6 أكتوبر")[0].date, date(2026, 10, 6))  # no such project
        self.assertEqual(parse("صرفت 500 رمل لأكتوبر", projects)[0].project, 5)
        self.assertIn("«5»", parse("صرفت 800 رمل لشقة 5", projects)[0].issues["project"])

    def test_spelling_differences(self):
        for text in ("لشقه التجمّع الخامس", "لشقة ألتجمع ألخامس", "لشقة التجمع الخامـس"):
            self.assertEqual(parse(f"صرفت 500 نقل {text}")[0].project, TAGAMOA, text)


class NumberTests(SimpleTestCase):
    def test_amounts(self):
        cases = {
            "3500": 3500, "٣٥٠٠": 3500, "3,500": 3500, "٣٬٥٠٠": 3500, "4250.50": "4250.50", "٤٢٥٠٫٥": "4250.5", "50 ألف": 50000, "50الف": 50000,
            "ألف": 1000, "ألفين": 2000, "ألف ونص": 1500, "ألفين ونص": 2500, "تلات تلاف ونص": 3500, "تلت تلاف وربع": 3250, "خمستلاف": 5000,
            "عشر تلاف إلا ربع": 9750, "ألفين إلا مية": 1900, "تلتمية وخمسين": 350, "ربعمية": 400, "ستوميه": 600, "ميتين وخمسين ألف": 250000,
            "خمسة وعشرين ألف": 25000, "مية وخمسين ألف": 150000, "حداشر ألف وخمسمية": 11500, "نص مليون": 500000, "مليون وميتين ألف": 1200000,
            "مليون ونص": 1500000, "3 آلاف و500": 3500, "2.5 مليون": 2500000, "ألف وتسعمية خمسة": 1900, "3500 جنيه ونص": "3500.5",
            "10 جنيه و25 قرش": "10.25", "خمسين": 50,
        }
        for text, value in cases.items():
            self.assertEqual(read_number(tokenize(text), 0).value, Decimal(value), text)

    def test_unclear_amounts(self):
        for text in ("3.500", "3،500", "1,50", "مية ونص", "100 دولار"):
            n = read_number(tokenize(text), 0)
            self.assertIsNone(n.value, text)
            self.assertTrue(n.issue, text)


class OtherParser(EntryParser):
    def parse(self, text, context):
        return ["other"]


class InterfaceTests(SimpleTestCase):
    @override_settings(QUICK_ENTRY_PARSER="finance.tests_parser.OtherParser")
    def test_parser_can_be_replaced(self):
        self.assertEqual(parse("أي كلام"), ["other"])
