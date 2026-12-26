import io
from datetime import date
from decimal import Decimal

from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from projects.tests_base import DecorTestCase, png

from .models import ActivityLog, Expense, Payment
from .tests_quick import CONFIRM, QuickTestCase

NEW = "/transactions/expense/new/"
DAY = date(2026, 12, 20)


def photo(fmt, name):
    buf = io.BytesIO()
    Image.new("RGB", (40, 30), (200, 200, 200)).save(buf, fmt)
    return SimpleUploadedFile(name, buf.getvalue())


class ReceiptTestCase(DecorTestCase):
    def setUp(self):
        super().setUp()
        self.login(self.engineer)

    def data(self, **kw):
        return {f"exp-{k}": v for k, v in {"amount": "500", "project": self.project_a.pk, "item": self.item().pk, "category": "materials",
                                           "date": "2026-12-20", "method": "cash", **kw}.items()}


class AttachTests(ReceiptTestCase):
    def test_accepted_and_refused_files(self):
        good = [photo("JPEG", "a.jpg"), photo("PNG", "a.PNG"), photo("WEBP", "a.webp"), SimpleUploadedFile("a.pdf", b"%PDF-1.4 x")]
        for i, f in enumerate(good):
            self.assertEqual(self.client.post(NEW, self.data(receipt=f, amount=100 + i)).status_code, 302, f.name)
        self.assertEqual([default_storage.size(e.receipt.name) > 0 for e in Expense.objects.all()], [True] * 4)
        bad = [SimpleUploadedFile("a.jpg", b"<html>"), SimpleUploadedFile("a.pdf", b"MZ"), SimpleUploadedFile("a.html", b"%PDF"), photo("BMP", "a.jpg"),
               SimpleUploadedFile("a.svg", b"<svg/>")]
        for f in bad:
            r = self.client.post(NEW, self.data(receipt=f, amount=900))
            self.assertIn("receipt", r.context["form"].errors, f.name)
        self.assertEqual(Expense.objects.count(), 4)

    def test_photo_added_later_is_logged(self):
        e = self.spend(self.project_a, 500)
        url = f"/transactions/expense/{e.pk}/receipt/"
        self.assertRedirects(self.client.post(url, {"receipt": photo("JPEG", "r.jpg"), "next": "/transactions/no-receipt/"}), "/transactions/no-receipt/")
        e.refresh_from_db()
        self.assertTrue(e.receipt)
        log = ActivityLog.objects.get()
        self.assertEqual((log.action, list(log.new_values), log.user), ("update", ["receipt"], self.engineer))
        self.client.post(url, {"receipt": SimpleUploadedFile("x.jpg", b"no")})
        self.client.post(url, {})
        self.assertEqual(ActivityLog.objects.count(), 1)
        self.assertEqual(self.client.post(url, {"receipt": png(), "next": "https://evil.example/"}).url, f"/transactions/expense/{e.pk}/")

    def test_private(self):
        e = self.spend(self.project_a, 500, receipt=photo("JPEG", "r.jpg"))
        self.login(self.client_a)  # the owner of the project
        self.assertEqual(self.client.get(e.receipt.url).status_code, 404)
        for url in (f"/transactions/expense/{e.pk}/receipt/", "/transactions/no-receipt/", "/transactions/similar/"):
            self.assertEqual((self.client.post(url) if "receipt/" in url and "no-" not in url else self.client.get(url)).status_code, 403, url)
        self.client.logout()
        self.assertEqual(self.client.get(e.receipt.url).status_code, 302)


class NoReceiptPageTests(ReceiptTestCase):
    def test_lists_only_expenses_without_a_receipt(self):
        self.spend(self.project_a, 500, receipt=png(), description="ليه إيصال")
        self.spend(self.project_a, "120.50", description="ناقص إيصال")
        self.spend(self.project_b, 80)
        self.pay(self.project_a, 999)
        r = self.client.get("/transactions/no-receipt/")
        self.assertEqual((r.context["count"], r.context["total"]), (2, Decimal("200.50")))
        self.assertContains(r, "ناقص إيصال")
        self.assertNotContains(r, "ليه إيصال")
        for q, n in ((f"project={self.project_b.pk}", 1), ("project=", 2), ("project=99999", 0), ("page=1", 2)):
            self.assertEqual(self.client.get(f"/transactions/no-receipt/?{q}").context["count"], n, q)
        self.assertEqual(self.client.get("/transactions/").context["no_receipt"], 2)


class SimilarTests(ReceiptTestCase):
    def test_warns_once_then_saves(self):
        first = self.spend(self.project_a, 500, date=DAY)
        r = self.client.post(NEW, self.data())
        self.assertContains(r, "ممكن يكون متسجل قبل كده")
        self.assertContains(r, f'name="exp-similar_ok" value="{first.pk}"')
        self.assertEqual(Expense.objects.count(), 1)
        self.assertEqual(self.client.post(NEW, self.data(similar_ok=str(first.pk))).status_code, 302)
        # now there are two, and only one of them was shown
        self.assertEqual(self.client.post(NEW, self.data(similar_ok=str(first.pk))).status_code, 200)

    def test_different_project_amount_or_date_is_not_similar(self):
        self.spend(self.project_a, 500, date=DAY)
        self.pay(self.project_a, 700, date=DAY)
        for change in ({"project": self.project_b.pk}, {"amount": "500.01"}, {"date": "2026-12-21"}, {"amount": "700"}):
            self.assertEqual(self.client.post(NEW, self.data(**change)).status_code, 302, change)

    def test_editing(self):
        a, b = self.spend(self.project_a, 500, date=DAY), self.spend(self.project_a, 500, date=DAY)
        other = self.spend(self.project_a, 900, date=DAY)
        self.assertEqual(self.client.post(f"/transactions/expense/{a.pk}/edit/", self.data(notes="x")).status_code, 302)  # already known
        r = self.client.post(f"/transactions/expense/{other.pk}/edit/", self.data())
        self.assertEqual((r.status_code, {e.pk for e in r.context["form"].similar}), (200, {a.pk, b.pk}))

    def test_live_check(self):
        e = self.spend(self.project_a, 500, date=DAY)
        get = lambda **kw: self.client.get("/transactions/similar/", {"project": self.project_a.pk, "amount": "500", "date": "2026-12-20", **kw}).content.decode().strip()
        self.assertIn(f"/transactions/expense/{e.pk}/", get())
        for kw in ({"exclude": e.pk}, {"amount": "501"}, {"amount": "x"}, {"project": ""}, {"date": "bad"}):
            self.assertEqual(get(**kw), "", kw)


class QuickReceiptTests(QuickTestCase):
    def test_each_card_has_its_own_photo(self):
        data = self.drafts(self.send())
        self.client.post(CONFIRM, data | {"d1-receipt": photo("JPEG", "r.jpg")})
        self.assertEqual([bool(e.receipt) for e in Expense.objects.order_by("pk")], [False, True])
        self.assertIn("receipt", ActivityLog.objects.get(object_id=Expense.objects.latest("pk").pk).new_values)

    def test_bad_photo_saves_nothing_and_asks_again(self):
        r = self.client.post(CONFIRM, self.drafts(self.send()) | {"d0-receipt": SimpleUploadedFile("r.jpg", b"no")})
        self.assertContains(r, "مش صورة سليمة")
        self.assertContains(r, "اختار صور الإيصالات تاني")
        self.assertEqual(Expense.objects.count(), 0)

    def test_repeat_is_shown_on_the_card(self):
        self.client.post(CONFIRM, self.drafts(self.send()))
        r = self.send()
        self.assertEqual([len(c.similar) for c in r.context["cards"]], [1, 1])
        data = self.drafts(r)
        self.client.post(CONFIRM, data | {"d0-similar_ok": ""})  # sent without having seen the warning
        self.assertEqual(Expense.objects.count(), 2)
        self.client.post(CONFIRM, data | {"d0-similar_ok": "", "d0-skip": "on"})  # the repeated one is left out
        self.assertEqual(Expense.objects.count(), 3)

    def test_payment_is_not_compared_with_expenses(self):
        r = self.send("خدت 5000 من عميل شقة التجمع")
        self.spend(self.project_a, 5000, date=r.context["cards"][0].initial["date"])
        self.assertEqual(self.client.post(CONFIRM, self.drafts(r)).status_code, 302)
        self.assertEqual(Payment.objects.count(), 1)
