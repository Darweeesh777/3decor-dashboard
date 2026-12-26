from decimal import Decimal

from django.test import SimpleTestCase

from finance.services import project_summary

from .fields import MoneyField
from .formatting import format_amount
from .models import Installment
from .templatetags import decor
from .tests_base import DecorTestCase

BIDI = '<bdi dir="ltr">{}</bdi>'


class FormatAmountTests(SimpleTestCase):
    CASES = [("4250.50", "4,250.50"), ("4250", "4,250"), ("4250.00", "4,250"), ("0", "0"), ("0.05", "0.05"), ("999.9", "999.90"),
             ("1000.01", "1,000.01"), ("1234567.89", "1,234,567.89"), ("999999999999.99", "999,999,999,999.99"), (None, "0"), ("", "0")]

    def test_rule(self):
        for value, text in self.CASES:
            self.assertEqual(format_amount(value), text, value)

    def test_every_display_uses_the_same_rule(self):
        for value, text in self.CASES:
            self.assertEqual(decor.num(value), text)
            self.assertEqual(decor.money(value), BIDI.format(text))
            self.assertEqual(decor.signed(value), BIDI.format("+" + text))
            self.assertTrue(decor.egp(value).startswith(BIDI.format(text)))
            if value:
                self.assertEqual(decor.logvalue(value, "amount"), BIDI.format(text))
                self.assertEqual(MoneyField().prepare_value(Decimal(value)), text)

    def test_negative(self):
        self.assertEqual(decor.money(Decimal("-4250.50")), BIDI.format("−4,250.50"))
        self.assertEqual(decor.signed(Decimal("-0.50")), BIDI.format("−0.50"))
        self.assertEqual(decor.outflow(Decimal("4250.50")), BIDI.format("−4,250.50"))


class ScreensTests(DecorTestCase):
    def setUp(self):
        super().setUp()
        self.payment = self.pay(self.project_a, "4250.50")
        self.expense = self.spend(self.project_a, "1100.25")

    def test_piasters_show_on_every_screen(self):
        self.login(self.engineer)
        a = self.project_a
        for url in ("/dashboard/", "/transactions/", f"/projects/{a.pk}/", f"/projects/{a.pk}/?tab=transactions", "/projects/?view=table",
                    f"/transactions/payment/{self.payment.pk}/", f"/transactions/payment/{self.payment.pk}/edit/", f"/clients/{self.client_a.pk}/"):
            r = self.client.get(url)
            self.assertContains(r, "4,250.50", msg_prefix=url)
            self.assertNotContains(r, "500,000.00", msg_prefix=url)
        self.assertContains(self.client.get("/dashboard/"), "3,150.25")
        self.login(self.client_a)
        for url in ("/me/", "/me/payments/"):
            r = self.client.get(url)
            self.assertContains(r, "4,250.50", msg_prefix=url)
            self.assertContains(r, "495,749.50", msg_prefix=url)

    def test_saved_message(self):
        self.login(self.engineer)
        r = self.client.post("/transactions/expense/new/", {"exp-amount": "2,000.75", "exp-project": self.project_a.pk, "exp-item": self.item().pk, "exp-category": "labor",
                             "exp-date": "2026-12-01", "exp-method": "cash"}, follow=True)
        self.assertContains(r, "2,000.75 ج.م")

    def test_installment_edit_box_keeps_piasters(self):
        """The box used to be filled without piasters, so saving it unchanged lost them."""
        inst = self.project_b.installments.first()
        Installment.objects.filter(pk=inst.pk).update(amount=Decimal("12345.75"))
        self.login(self.engineer)
        self.assertContains(self.client.get(f"/projects/{self.project_b.pk}/"), 'value="12,345.75"')

    def test_calculation_is_unchanged(self):
        s = project_summary(self.project_a)
        self.assertEqual((s["collected"], s["spent"], s["net"], s["remaining"]),
                         (Decimal("4250.50"), Decimal("1100.25"), Decimal("3150.25"), Decimal("495749.50")))

    def test_entry_dialog_receives_project_figures(self):
        """The dialog's data was encoded twice, so it showed NaN and an empty list of stages."""
        self.login(self.engineer)
        r = self.client.get("/dashboard/")
        self.assertContains(r, f'<script id="txn-data" type="application/json">{{"{self.project_a.pk}": {{')
        self.assertEqual(r.context["txn_data"][self.project_a.pk]["net"], 3150.25)
        self.assertEqual(len(r.context["txn_data"][self.project_a.pk]["stages"]), 8)
