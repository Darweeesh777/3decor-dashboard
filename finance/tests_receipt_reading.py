from datetime import date
from decimal import Decimal

from projects.tests_base import DecorTestCase

from .models import ActivityLog, Expense
from .parsing.receipt import CHECK, read_receipt
from .quick_entry import _context
from .tests_quick import CONFIRM

# What the reader really returned for a printed sample: photographed at an angle, and drawn with a handwriting font.
PRINTED = """التاريخ: 2026 / 12/ 26 مورد تجريبي ‎١‏
‏إيصال استلام نقدية ٍ
71 .مله
استلمنا من السيد: شركة تجريبية
مبلغ وقدره: 700 جنيه (سبعمانة جنيه) نقذا / شيك رقم: نقذا
وذلك قيمة: رمل. نقلة واحدة
المستلم الختم
- : حم سوسمسن- الل"""
BLURRED = """التاريخ: 2026 / 26/12
مورد تجريبي
وصر كا عليه إسعمالة علا |-|_ نقذا / شيك رقم: نقدًا _- ا
| وذلك قيمة: رمل؛ نقلة واحدة شَبَتََ"""
HANDWRITING = """التاريخ: 2026 / 26/12 مورد تجريبي
00 ججليه (سرائة بجنيد) قر
مبلغ وقدرة:؛ السسسسسس.... نقذ / شيك (هة: ست
رمل, لقلة واحهرة
وذلك هيه :ااا"""


class ReadingTests(DecorTestCase):
    def read(self, *texts):
        return read_receipt(texts, _context().__class__(**{**_context().__dict__, "today": date(2026, 12, 27)}))

    def test_printed_receipt(self):
        for texts in ((PRINTED,), (PRINTED, BLURRED), (BLURRED, PRINTED)):
            d = self.read(*texts)
            self.assertEqual((d.kind, d.amount, d.date, d.method, d.item, d.category),
                             ("expense", Decimal(700), date(2026, 12, 26), "cash", self.item("مباني").pk, "materials"))
            self.assertEqual(d.description, "رمل نقلة واحدة")
            self.assertEqual((d.issues["amount"], d.issues["date"]), (CHECK, CHECK))  # filled, but always to be checked
            self.assertIn("project", d.issues)

    def test_handwriting_leaves_the_amount_empty(self):
        d = self.read(HANDWRITING)
        self.assertIsNone(d.amount)
        self.assertIn("اكتبه", d.issues["amount"])

    def test_stray_marks_are_not_a_description(self):
        self.assertEqual(self.read("وذلك قيمة: 9 |").description, "")

    def test_amounts(self):
        for text, amount in {
            "الإجمالي 900\nالخصم 50\nالصافي 850": 850, "الإجمالي: 1,250.50 ج.م": "1250.50", "أسمنت 5 × 200\nالإجمالي 1000": 1000, "المبلغ ٧٠٠ جنيه": 700,
            "رمل 700 جنيه": 700, "Total 450": 450,
            "الإجمالي 700\nالإجمالي 100": None, "مبلغ 1.500 جنيه": None, "رمل 700 جنيه\nزلط 300 جنيه": None, "ت 01001234567": None, "رقم 55": None, "": None,
            "مبلغ 1 500": None,
        }.items():
            self.assertEqual(self.read(text).amount, amount and Decimal(amount), text)

    def test_two_readings_that_disagree(self):
        d = self.read("مبلغ 700 جنيه\nالتاريخ 20/12/2026", "مبلغ 100 جنيه\nالتاريخ 26/12/2026")
        self.assertEqual((d.amount, d.date), (None, None))

    def test_dates(self):
        for text, day in {
            "26/12/2026": date(2026, 12, 26), "٢٦-١٢-٢٠٢٦": date(2026, 12, 26), "5/3/26": date(2026, 3, 5), "2026/12/26": date(2026, 12, 26),
            "2026/5/3": None, "31/2/2026": None, "28/12/2026": None, "1/1/1999": None, "20/12/2026 26/12/2026": None, "": None, "010-1234-5678": None,
        }.items():
            self.assertEqual(self.read(f"التاريخ: {text}").date, day, text)

    def test_methods(self):
        for text, method in {"نقدا / شيك رقم": "", "نقدا / شيك رقم نقدا": "cash", "دفع كاش": "cash", "انستاباي": "bank", "رمل": "cash", "شيك 123": ""}.items():
            self.assertEqual(self.read(text).method, method, text)

    def test_odd_text_does_not_crash(self):
        for text in ("|", "٪٪ // --", "مبلغ", "وذلك قيمة:", "1/1/1/1", "مبلغ " * 300, "<script>", "🙂 700"):
            self.read(text, text)


class PageTests(DecorTestCase):
    def test_reading_saves_nothing_then_confirming_saves(self):
        self.login(self.engineer)
        page = self.client.get("/transactions/receipt/")
        self.assertContains(page, "data-read")
        r = self.client.post("/transactions/receipt/read/", {"text": [PRINTED, BLURRED]}).json()
        self.assertEqual((r["values"]["amount"], r["values"]["method"]), ("700", "cash"))
        self.assertEqual((Expense.objects.count(), ActivityLog.objects.count()), (0, 0))
        self.assertEqual(self.client.post("/transactions/receipt/read/", {}).json()["values"]["amount"], "")
        data = {f"d0-{k}": v for k, v in r["values"].items()} | {"d0-kind": "expense", "d0-project": self.project_a.pk, "d0-date": "2026-12-26",
                                                                 "token": page.context["token"], "count": 1, "text": PRINTED}
        self.client.post(CONFIRM, data)
        self.assertEqual((Expense.objects.get().amount, Expense.objects.get().source_text), (700, PRINTED))

    def test_only_engineers(self):
        for user, status in ((self.client_a, 403), (None, 302)):
            self.client.logout()
            if user:
                self.login(user)
            self.assertEqual(self.client.get("/transactions/receipt/").status_code, status)
            self.assertEqual(self.client.post("/transactions/receipt/read/", {"text": "x"}).status_code, status)
