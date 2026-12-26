import re
from datetime import date, datetime, timedelta, timezone as tz
from decimal import Decimal
from unittest import mock

from django.utils import timezone

from projects.tests_base import DecorTestCase

from .models import ActivityLog, CategoryKeyword, Expense, Payment, QuickEntrySubmission
from .quick_entry import parse_text

URL, CONFIRM, WORDS = "/transactions/quick/", "/transactions/quick/confirm/", "/transactions/keywords/"
TEXT = "صرفت 3500 جنيه أسمنت ورمل لشقة التجمع و1200 للسباك"


class QuickTestCase(DecorTestCase):
    def setUp(self):
        super().setUp()
        self.project_a.name = "شقة التجمع الخامس"
        self.project_a.save()
        self.login(self.engineer)

    def send(self, text=TEXT):
        return self.client.post(URL, {"text": text})

    def drafts(self, response, **changes):
        """The form a browser would send back, with every missing date and method filled in."""
        data = {"token": str(response.context["token"]), "count": len(response.context["cards"]), "text": response.context["text"]}
        for card in response.context["cards"]:
            for name in card.fields:
                value = card[name].value()
                if value not in (None, "", False):
                    data[f"{card.prefix}-{name}"] = value
            data[f"{card.prefix}-similar_ok"] = card.similar_ids  # the page sends back the warnings it has shown
            data.setdefault(f"{card.prefix}-date", "2026-12-20")
            data.setdefault(f"{card.prefix}-method", "cash")
        return data | changes


class DraftTests(QuickTestCase):
    def test_nothing_is_saved_before_confirming(self):
        r = self.send()
        self.assertEqual(len(r.context["cards"]), 2)
        self.assertContains(r, "3,500")
        self.assertEqual((Expense.objects.count(), ActivityLog.objects.count(), QuickEntrySubmission.objects.count()), (0, 0, 0))

    def test_missing_fields_are_highlighted(self):
        card = self.send("صرفت 3500").context["cards"][0]
        self.assertEqual({f.name for f, note in card.cells() if note}, {"project", "item", "category"})

    def test_unmentioned_date_and_method_are_today_and_cash(self):
        today = timezone.localdate()
        for text in (TEXT, "استلمت 5000 قسط", "صرفت 500 نقل، 300 بوفيه"):
            for d in parse_text(text):
                self.assertEqual((d.date, d.method, {"date", "method"} & d.issues.keys()), (today, "cash", set()), text)
        d = parse_text("صرفت 500 نقل امبارح تحويل")[0]
        self.assertEqual((d.date, d.method), (today - timedelta(days=1), "bank"))

    def test_payment_without_a_type_is_an_installment(self):
        for text, kind, payment_type, noted in (
            ("خدت دفعة 5000 من عميل شقة التجمع", "payment", "installment", False),
            ("استلمت 5000 مقدم من شقة التجمع", "payment", "deposit", False),
            ("استلمت 5000 مقدم وقسط من شقة التجمع", "payment", "", True),  # which one?
            ("خدت 500 من السباك", "", "", True),
            ("صرفت 500 نقل", "expense", "", False),
        ):
            d = parse_text(text)[0]
            self.assertEqual((d.kind, d.payment_type, "payment_type" in d.issues), (kind, payment_type, noted), text)

    def test_unclear_date_or_method_stays_empty(self):
        for text in ("صرفت 500 نقل الأسبوع اللي فات", "صرفت 500 نقل الخميس", "صرفت 500 نقل في نوفمبر", "هدفع بكره 500 نقل", "الشهر الماضي:\nنقل 500", "صرفت 500 نقل 31/2",
                     "صرفت 500 نقل 15/12/2099"):
            d = parse_text(text)[-1]
            self.assertEqual((d.date, d.method, "date" in d.issues), (None, "cash", True), text)
        for text in ("صرفت 500 نقل فيزا", "صرفت 500 نقل كاش وتحويل"):
            d = parse_text(text)[0]
            self.assertEqual((d.method, "method" in d.issues, d.date), ("", True, timezone.localdate()), text)

    def test_unknown_project_is_empty_and_named(self):
        r = self.send("صرفت 500 نقل لشقة مدينتي")
        self.assertIsNone(r.context["cards"][0]["project"].value())
        self.assertContains(r, "«مدينتي» مش موجود")

    def test_similar_projects_are_offered_and_stay_after_an_error(self):
        self.project_b.name = "فيلا التجمع الأول"
        self.project_b.save()
        r = self.send("صرفت 500 نقل للتجمع")
        for response in (r, self.client.post(CONFIRM, self.drafts(r))):
            for p in (self.project_a, self.project_b):
                self.assertContains(response, f'data-pick="{p.pk}"')
        self.assertEqual(Expense.objects.count(), 0)

    def test_not_understood_or_empty_or_long(self):
        for text in ("أهلا", "", "ا" * 2001):
            r = self.send(text)
            self.assertNotIn("cards", r.context)
            self.assertTrue(r.context["quick_form"].errors)
        self.assertNotIn("cards", self.send(" و".join(["100 نقل"] * 21)).context)

    def test_cairo_date(self):
        # 23:00 UTC on 25 December is 01:00 on the 26th in Cairo
        with mock.patch("django.utils.timezone.now", return_value=datetime(2026, 12, 25, 23, 0, tzinfo=tz.utc)):
            self.assertEqual(parse_text("صرفت 5000 نقل النهارده")[0].date, date(2026, 12, 26))
            self.assertEqual(parse_text("صرفت 5000 نقل امبارح")[0].date, date(2026, 12, 25))

    def test_box_is_on_dashboard_and_expense_page(self):
        for url in ("/dashboard/", "/transactions/expense/new/"):
            self.assertContains(self.client.get(url), "اكتب أو قول المصروف")
        self.assertNotContains(self.client.get("/transactions/payment/new/"), "اكتب أو قول المصروف")


class ConfirmTests(QuickTestCase):
    def test_confirm_saves_with_original_text_and_history(self):
        r = self.client.post(CONFIRM, self.drafts(self.send()), follow=True)
        self.assertContains(r, "تم تسجيل")
        rows = list(Expense.objects.order_by("pk").values_list("amount", "category", "project", "source_text", "created_by"))
        common = (self.project_a.pk, TEXT, self.engineer.pk)
        self.assertEqual(rows, [(Decimal(3500), "materials", *common), (Decimal(1200), "labor", *common)])
        self.assertEqual(set(ActivityLog.objects.values_list("action", "kind", "object_id")), {("create", "expense", e.pk) for e in Expense.objects.all()})
        self.assertEqual(ActivityLog.objects.first().new_values["source_text"], TEXT)
        self.assertContains(self.client.get(f"/transactions/expense/{Expense.objects.first().pk}/"), TEXT)

    def test_payment(self):
        r = self.send("استلمت 50 ألف من شقة التجمع الخامس قسط")
        self.client.post(CONFIRM, self.drafts(r))
        p = Payment.objects.get()
        self.assertEqual((p.amount, p.payment_type, p.project), (Decimal(50000), "installment", self.project_a))
        self.assertEqual(ActivityLog.objects.get().kind, "payment")

    def test_confirming_twice_saves_once(self):
        data = self.drafts(self.send())
        self.client.post(CONFIRM, data)
        r = self.client.post(CONFIRM, data, follow=True)
        self.assertContains(r, "اتسجل قبل كده")
        self.assertEqual((Expense.objects.count(), ActivityLog.objects.count()), (2, 2))

    def test_same_sentence_again_is_a_new_entry(self):
        for _ in range(2):
            self.client.post(CONFIRM, self.drafts(self.send()))
        self.assertEqual(Expense.objects.count(), 4)

    def test_edits_win_over_the_text(self):
        self.client.post(CONFIRM, self.drafts(self.send(), **{"d0-amount": "4,250.50", "d0-project": self.project_b.pk, "d1-skip": "on", "d1-amount": ""}))
        e = Expense.objects.get()
        self.assertEqual((e.amount, e.project), (Decimal("4250.50"), self.project_b))

    def test_incomplete_card_saves_nothing_then_the_same_page_can_be_completed(self):
        data = self.drafts(self.send())
        r = self.client.post(CONFIRM, data | {"d1-method": ""})
        self.assertContains(r, "مفيش حاجة اتسجلت")
        self.assertEqual((Expense.objects.count(), QuickEntrySubmission.objects.count()), (0, 0))
        self.client.post(CONFIRM, data)
        self.assertEqual(Expense.objects.count(), 2)

    def test_required_choices(self):
        data = self.drafts(self.send())
        for change in ({"d0-kind": ""}, {"d0-category": ""}, {"d0-item": ""}, {"d0-item": "999999"}, {"d0-kind": "payment", "d0-payment_type": ""}, {"d0-project": "999999"},
                       {"d0-project": ""}, {"d0-amount": "0"}, {"d0-amount": "-5"}, {"d0-date": ""}, {"d0-kind": "x"}):
            self.assertEqual(self.client.post(CONFIRM, data | change).status_code, 200, change)
        self.assertEqual(Expense.objects.count() + Payment.objects.count(), 0)

    def test_failure_in_the_middle_saves_nothing(self):
        data = self.drafts(self.send())
        real, calls = ActivityLog.save, []

        def fail_second(log, *a, **k):
            calls.append(1)
            if len(calls) == 2:
                raise RuntimeError
            return real(log, *a, **k)

        with mock.patch.object(ActivityLog, "save", fail_second), self.assertRaises(RuntimeError):
            self.client.post(CONFIRM, data)
        self.assertEqual((Expense.objects.count(), ActivityLog.objects.count(), QuickEntrySubmission.objects.count()), (0, 0, 0))

    def test_all_skipped_or_bad_page(self):
        data = self.drafts(self.send())
        self.client.post(CONFIRM, data | {"d0-skip": "on", "d1-skip": "on"})
        for bad in ({"token": "x"}, {"token": ""}, {"count": "0"}, {"count": "abc"}):
            self.assertEqual(self.client.post(CONFIRM, data | bad).status_code, 302)
        self.assertEqual(Expense.objects.count(), 0)


class PermissionTests(QuickTestCase):
    def test_clients_and_visitors_are_blocked(self):
        word = CategoryKeyword.objects.first()
        for who, status in ((self.client_a, 403), (None, 302)):
            self.client.logout()
            if who:
                self.login(who)
            for url in (URL, WORDS):
                self.assertEqual(self.client.get(url).status_code, status)
                self.assertEqual(self.client.post(url, {"text": TEXT}).status_code, status)
            for url in (CONFIRM, f"{WORDS}{word.pk}/delete/"):
                self.assertEqual(self.client.post(url, {}).status_code, status)
        self.assertTrue(CategoryKeyword.objects.filter(pk=word.pk).exists())

    def test_client_never_sees_the_original_text(self):
        """One sentence can hold a client's payment and an internal expense."""
        self.client.post(CONFIRM, self.drafts(self.send("استلمت 50 ألف من شقة التجمع الخامس قسط وصرفت 777 نقل لشقة التجمع الخامس")))
        self.assertEqual((Payment.objects.count(), Expense.objects.count()), (1, 1))
        # the engineer's notice was never shown; signing in as somebody else must drop it
        self.client.post("/logout/")
        self.client.post("/login/", {"username": "clienta", "password": self.password})
        for url in ("/me/", "/me/payments/"):
            r = self.client.get(url)
            self.assertContains(r, "50,000")
            self.assertNotContains(r, "777")
            self.assertNotContains(r, "صرفت")


class KeywordTests(QuickTestCase):
    def test_defaults_exist(self):
        self.assertEqual(CategoryKeyword.objects.get(key="سباك").category, "labor")
        self.assertEqual(CategoryKeyword.objects.get(key="اسمنت").category, "materials")

    def test_add_change_and_delete(self):
        self.assertEqual(parse_text("صرفت 500 كراكيب")[0].category, "")
        self.client.post(WORDS, {"word": "كراكيب", "category": "materials"})
        self.assertEqual(parse_text("صرفت 500 كراكيب")[0].category, "materials")
        self.client.post(WORDS, {"word": "الكَراكيب", "category": "equipment"})  # same word, other spelling: changed, not repeated
        word = CategoryKeyword.objects.get(key="كراكيب")
        self.assertEqual(parse_text("صرفت 500 كراكيب")[0].category, "equipment")
        self.client.post(f"{WORDS}{word.pk}/delete/")
        self.assertEqual(parse_text("صرفت 500 كراكيب")[0].category, "")

    def test_bad_words(self):
        n = CategoryKeyword.objects.count()
        for word, category in (("", "labor"), ("123", "labor"), ("كلمة", ""), ("كلمة", "x")):
            self.assertEqual(self.client.post(WORDS, {"word": word, "category": category}).status_code, 200)
        self.assertEqual(CategoryKeyword.objects.count(), n)
        self.assertTrue(re.search("سباك", self.client.get(WORDS).content.decode()))
