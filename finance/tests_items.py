import json
from decimal import Decimal
from importlib import import_module

from django.apps import apps

from projects.models import Project
from projects.tests_base import DecorTestCase

from .models import ActivityLog, CategoryKeyword, Expense, ExpenseItem, ItemPhrase
from .parsing.defaults import DEFAULT_ITEMS
from .quick_entry import parse_text
from .services import company_fee, company_summary, item_spending, project_summary

LISTS = "/transactions/keywords/"


class ItemTestCase(DecorTestCase):
    def setUp(self):
        super().setUp()
        self.login(self.engineer)

    def data(self, **kw):
        return {f"exp-{k}": v for k, v in {"amount": "500", "project": self.project_a.pk, "item": self.item().pk, "category": "materials",
                                           "date": "2026-12-20", "method": "cash", **kw}.items()}


class ExpenseItemTests(ItemTestCase):
    def test_default_items(self):
        names = list(ExpenseItem.objects.values_list("name", flat=True))
        self.assertEqual(names, [n for n, _, _ in DEFAULT_ITEMS])
        self.assertEqual((len(names), names[0], names[-1]), (21, "تصميم وإشراف", "أخرى"))

    def test_new_expense_needs_an_item(self):
        r = self.client.post("/transactions/expense/new/", self.data(item=""))
        self.assertIn("item", r.context["form"].errors)
        self.client.post("/transactions/expense/new/", self.data())
        e = Expense.objects.get()
        self.assertEqual((e.item.name, e.label), ("مباني", "مباني"))
        self.assertEqual(ActivityLog.objects.get().new_values["item"], "مباني")

    def test_old_expense_may_stay_without_item_but_not_lose_one(self):
        e = self.spend(self.project_a, 100)
        url = f"/transactions/expense/{e.pk}/edit/"
        self.assertEqual(self.client.post(url, self.data(item="")).status_code, 302)
        self.assertEqual(self.client.post(url, self.data()).status_code, 302)
        log = ActivityLog.objects.first()
        self.assertEqual((log.old_values, log.new_values), ({"item": ""}, {"item": "مباني"}))
        self.assertEqual(self.client.post(url, self.data(item="")).status_code, 200)

    def test_filter_and_detail(self):
        e = self.spend(self.project_a, 100, item=self.item("رخام"))
        self.spend(self.project_a, 200)
        self.pay(self.project_a, 300)
        count = lambda q: self.client.get("/transactions/?" + q).context["count"]
        self.assertEqual([count(f"item={e.item_id}"), count("item=none"), count("item="), count(f"item={e.item_id}&kind=in")], [1, 1, 3, 0])
        self.assertContains(self.client.get(f"/transactions/expense/{e.pk}/"), "رخام")

    def test_spending_by_item(self):
        plumbing = self.item("سباكة وصحي")
        self.spend(self.project_a, "100.50", item=plumbing, category="materials")
        self.spend(self.project_a, 50, item=plumbing, category="labor")
        self.spend(self.project_a, 7, item=plumbing, category="transport")
        self.spend(self.project_a, 20, category="labor")
        self.spend(self.project_b, 999, item=plumbing)
        rows = item_spending(self.project_a)
        self.assertEqual([(r["name"], r["total"], r["materials"], r["labor"], r["rest"]) for r in rows],
                         [("سباكة وصحي", Decimal("157.50"), Decimal("100.50"), 50, 7), ("بدون بند", 20, 0, 20, 0)])
        self.assertEqual(sum(r["total"] for r in rows), project_summary(self.project_a)["spent"])
        self.assertContains(self.client.get(f"/projects/{self.project_a.pk}/"), "157.50")

    def test_suggestions_reach_the_page(self):
        r = self.client.get("/transactions/expense/new/")
        phrases = r.context["txn_phrases"]
        self.assertIn("تحت حساب", phrases["all"])
        self.assertIn("طلبات السباك", phrases[self.item("سباكة وصحي").pk])
        self.assertContains(r, 'id="txn-phrases"')
        json.dumps(phrases)


class ListsTests(ItemTestCase):
    def post(self, url, **data):
        return self.client.post(url, data, follow=True)

    def test_add_rename_delete_item(self):
        self.post("/transactions/items/new/", name="حمام سباحة")
        names = list(ExpenseItem.objects.values_list("name", flat=True))
        self.assertEqual(names[-2:], ["حمام سباحة", "أخرى"])
        self.assertContains(self.post("/transactions/items/new/", name="حمام سباحة"), "البند ده موجود")
        pk = self.item("حمام سباحة").pk
        self.post(f"/transactions/items/{pk}/rename/", name="حمامات سباحة")
        self.post(LISTS, item=pk, word="فلتر", category="")
        self.post(f"/transactions/items/{pk}/delete/")
        self.assertFalse(ExpenseItem.objects.filter(pk=pk).exists())
        self.assertFalse(CategoryKeyword.objects.filter(key="فلتر").exists())  # it meant only that item

    def test_used_item_cannot_be_deleted(self):
        item = self.item("سباكة وصحي")
        self.spend(self.project_a, 100, item=item)
        words, phrases = CategoryKeyword.objects.count(), ItemPhrase.objects.count()
        self.assertContains(self.post(f"/transactions/items/{item.pk}/delete/"), "عليه مصروفات")
        self.assertEqual((CategoryKeyword.objects.count(), ItemPhrase.objects.count()), (words, phrases))

    def test_phrases_and_words(self):
        item = self.item("رخام")
        for _ in range(2):
            self.post("/transactions/phrases/new/", item=item.pk, text="رخام شباك")
        phrase = ItemPhrase.objects.get(text="رخام شباك")
        self.post(f"/transactions/phrases/{phrase.pk}/delete/")
        self.assertFalse(ItemPhrase.objects.filter(text="رخام شباك").exists())
        self.post("/transactions/phrases/new/", item="", text="دفعة أولى")
        self.assertIsNone(ItemPhrase.objects.get(text="دفعة أولى").item)
        self.post(LISTS, item=item.pk, word="كوارتز", category="materials")
        d = parse_text("صرفت 900 كوارتز")[0]
        self.assertEqual((d.item, d.category), (item.pk, "materials"))

    def test_only_engineers(self):
        item = self.item()
        urls = [LISTS, "/transactions/items/new/", "/transactions/phrases/new/", f"/transactions/items/{item.pk}/rename/",
                f"/transactions/items/{item.pk}/delete/", f"/transactions/phrases/{ItemPhrase.objects.first().pk}/delete/"]
        self.login(self.client_a)
        for url in urls:
            self.assertEqual(self.client.post(url, {"name": "x", "text": "x"}).status_code, 403, url)
        self.client.logout()
        for url in urls:
            self.assertEqual(self.client.post(url, {"name": "x"}).status_code, 302, url)
        self.assertEqual(ExpenseItem.objects.count(), 21)

    def test_defaults_do_not_override_the_engineer(self):
        """The migration, run on a database where the engineer had changed one word and removed another."""
        Expense.objects.all().delete(), ItemPhrase.objects.all().delete()
        CategoryKeyword.objects.filter(key="سباك").update(category="other", item=None)
        CategoryKeyword.objects.filter(key="اسمنت").delete()
        ExpenseItem.objects.all().delete()
        import_module("finance.migrations.0004_expense_items").add_default_items(apps, None)
        word = CategoryKeyword.objects.get(key="سباك")
        self.assertEqual((word.category, word.item.name), ("other", "سباكة وصحي"))
        self.assertFalse(CategoryKeyword.objects.filter(key="اسمنت").exists())
        self.assertEqual(ExpenseItem.objects.count(), 21)


class QuickItemTests(ItemTestCase):
    def test_item_type_and_description_from_the_sentence(self):
        for text, item, category, description in (
            ("تحت حساب السباك 5000", "سباكة وصحي", "labor", "تحت حساب السباك"),
            ("باقي حساب النقاش 5000", "دهانات", "labor", "باقي حساب النقاش"),
            ("صرفت 5000 مصنعية السيراميك", "أرضيات وسيراميك", "labor", "مصنعية السيراميك"),
            ("صرفت 5000 تكسير السيراميك", "تكسير ورتش", "labor", "تكسير السيراميك"),
            ("صرفت 5000 خامات تأسيس الكهرباء", "كهرباء وإضاءة", "materials", "خامات تأسيس الكهرباء"),
            ("صرفت 5000 عربون الألوميتال", "ألوميتال وشاتر وزجاج", "materials", "عربون الألوميتال"),
            ("صرفت 5000 مواسير التكييف", "تكييف وشفاطات", "materials", "مواسير التكييف"),
            ("تحت حساب الإشراف 5000", "تصميم وإشراف", "other", "تحت حساب الإشراف"),
        ):
            with self.subTest(text):
                d = parse_text(text)[0]
                self.assertEqual((d.kind, ExpenseItem.objects.filter(pk=d.item).first(), d.category, d.description, d.amount),
                                 ("expense", self.item(item), category, description, Decimal(5000)))

    def test_unclear_item_is_left_empty_with_a_reason(self):
        two = parse_text("صرفت 5000 سيراميك ودهان")[0]
        self.assertEqual((two.item, two.category), (None, "materials"))
        self.assertIn("أكتر من بند", two.issues["item"])
        none = parse_text("صرفت 5000 مصنعية")[0]
        self.assertEqual((none.item, none.category), (None, "labor"))
        self.assertIn("item", none.issues)

    def test_a_remaining_balance_is_still_not_an_expense(self):
        d = parse_text("صرفت 5000 أسمنت والباقي 2000")
        self.assertTrue(any("kind" in x.issues for x in d))


class FeeTests(ItemTestCase):
    def setUp(self):
        super().setUp()
        self.pay(self.project_a, 100000)
        self.spend(self.project_a, "30000.10")

    def set_fee(self, kind, percent=None):
        self.project_a.fee_type, self.project_a.fee_percent = kind, percent
        self.project_a.save()
        return company_fee(Project.objects.get(pk=self.project_a.pk), project_summary(self.project_a))

    def edit(self, **kw):
        p = self.project_a
        data = {"name": p.name, "client": p.client_id, "address": p.address, "area": "180", "contract_value": "500000", "start_date": "2026-06-01",
                "status": "in_progress", "progress": "40", "stages-TOTAL_FORMS": "0", "stages-INITIAL_FORMS": "0", **kw}
        r = self.client.post(f"/projects/{p.pk}/edit/", data)
        p.refresh_from_db()
        return r

    def test_percentage_is_calculated_from_expenses(self):
        fee = self.set_fee("percent", Decimal("12.5"))
        self.assertEqual((fee["amount"], fee["net"]), (Decimal("3750.01"), Decimal("66249.89")))
        self.spend(self.project_a, 10000)
        self.assertEqual(self.set_fee("percent", Decimal("12.5"))["amount"], Decimal("5000.01"))
        self.assertEqual(company_summary()["balance"], Decimal("59999.90"))  # not taken from the company's cash
        self.assertContains(self.client.get(f"/projects/{self.project_a.pk}/"), "5,000.01")

    def test_fixed_amount_is_an_ordinary_expense(self):
        self.assertEqual(self.set_fee("fixed"), {"type": "fixed"})
        self.spend(self.project_a, 5000, item=self.item("تصميم وإشراف"), category="other")
        self.assertEqual(project_summary(self.project_a)["net"], Decimal("64999.90"))

    def test_choice_is_validated(self):
        for bad in ({"fee_type": "percent"}, {"fee_type": "percent", "fee_percent": "0"}, {"fee_type": "percent", "fee_percent": "101"},
                    {"fee_type": "percent", "fee_percent": "abc"}, {"fee_type": "x"}):
            r = self.edit(**bad)
            self.assertEqual((r.status_code, self.project_a.fee_type), (200, ""), bad)
        self.assertEqual(self.edit().status_code, 302)  # projects from before the choice can still be edited
        self.edit(fee_type="percent", fee_percent="١٥")
        self.assertEqual((self.project_a.fee_type, self.project_a.fee_percent), ("percent", 15))
        self.assertEqual(self.edit().status_code, 200)  # once chosen it cannot be emptied
        self.edit(fee_type="fixed", fee_percent="abc")
        self.assertEqual((self.project_a.fee_type, self.project_a.fee_percent), ("fixed", None))

    def test_new_project_must_choose(self):
        r = self.client.post("/projects/new/", {"name": "شقة"})
        self.assertIn("fee_type", r.context["form"].errors)

    def test_balance_after_fee_is_in_the_project_header(self):
        self.login(self.engineer)
        url = self.project_a.get_absolute_url()
        self.set_fee("fixed")
        self.assertNotContains(self.client.get(url), "الباقي بعد الإشراف")
        self.set_fee("percent", Decimal("15"))
        self.assertContains(self.client.get(url), "الباقي بعد الإشراف", count=1)
        self.login(self.client_a)
        self.assertNotContains(self.client.get("/me/"), "الإشراف")

    def test_client_sees_neither_fee_nor_items(self):
        self.set_fee("percent", Decimal("12.34"))
        self.spend(self.project_a, 777, item=self.item("رخام"))
        self.login(self.client_a)
        for url in ("/me/", "/me/payments/"):
            r = self.client.get(url)
            for secret in ("نسبة الربح", "حساب الشركة", "12.34", "رخام", "777", "txn-phrases"):
                self.assertNotContains(r, secret, msg_prefix=url)
        self.assertEqual(self.client.get(f"/projects/{self.project_a.pk}/").status_code, 403)
