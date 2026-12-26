from datetime import date
from decimal import Decimal

from finance import services
from finance.models import CompanySettings, Expense, Payment
from projects.tests_base import DecorTestCase, png


class CalculationTests(DecorTestCase):
    def test_spec_example(self):
        """Contract 500,000, paid 200,000, spent 120,000 → remaining 300,000, net 80,000."""
        self.pay(self.project_a, 150000)
        self.pay(self.project_a, 50000)
        self.spend(self.project_a, 70000)
        self.spend(self.project_a, 50000)
        s = services.project_summary(self.project_a)
        self.assertEqual(s["collected"], 200000)
        self.assertEqual(s["spent"], 120000)
        self.assertEqual(s["remaining"], 300000)
        self.assertEqual(s["net"], 80000)

    def test_company_totals_and_opening_balance(self):
        self.pay(self.project_a, 200000)
        self.pay(self.project_b, 100000)
        self.spend(self.project_b, 50000)
        cs = CompanySettings.load()
        cs.opening_balance = Decimal(25000)
        cs.save()
        c = services.company_summary()
        self.assertEqual((c["collected"], c["spent"], c["balance"]), (300000, 50000, 275000))

    def test_with_totals_does_not_double_count(self):
        for _ in range(3):
            self.pay(self.project_a, 1000)
        for _ in range(2):
            self.spend(self.project_a, 500)
        p = services.with_totals().get(pk=self.project_a.pk)
        self.assertEqual((p.collected, p.spent), (3000, 1000))

    def test_installment_status_follows_payments(self):
        inst = list(self.project_a.installments.all())
        self.pay(self.project_a, inst[0].amount + 1000)
        rows = services.installment_schedule(self.project_a, today=date(2026, 6, 2))
        self.assertEqual(rows[0]["state"], "paid")
        self.assertEqual(rows[1]["state"], "next")
        self.assertEqual(rows[1]["outstanding"], inst[1].amount - 1000)
        self.assertEqual(rows[2]["state"], "later")
        late = services.installment_schedule(self.project_a, today=date(2027, 1, 1))
        self.assertEqual(late[1]["state"], "late")

    def test_remaining_never_negative(self):
        self.pay(self.project_a, 600000)
        self.assertEqual(services.project_summary(self.project_a)["remaining"], 0)


class RecordingTests(DecorTestCase):
    def test_record_payment_updates_project_company_and_client(self):
        self.login(self.engineer)
        r = self.client.post("/transactions/payment/new/", {
            "pay-amount": "200,000", "pay-project": self.project_a.pk, "pay-payment_type": "deposit", "pay-date": "2026-12-01",
            "pay-method": "bank", "pay-description": "الدفعة الأولى", "pay-notes": "", "pay-receipt": png("r.png"),
            "next": f"/projects/{self.project_a.pk}/"})
        self.assertRedirects(r, f"/projects/{self.project_a.pk}/", fetch_redirect_response=False)
        p = Payment.objects.get()
        self.assertEqual((p.amount, p.created_by, bool(p.receipt)), (200000, self.engineer, True))
        self.assertEqual(services.project_summary(self.project_a)["remaining"], 300000)
        self.assertEqual(services.company_summary()["collected"], 200000)
        self.client.force_login(self.client_a)
        r = self.client.get("/me/payments/")
        self.assertContains(r, "200,000")
        self.assertContains(r, "300,000")  # remaining

    def test_record_expense_with_stage(self):
        self.login(self.engineer)
        stage = self.project_a.stages.first()
        self.client.post("/transactions/expense/new/", {
            "exp-amount": "120000", "exp-project": self.project_a.pk, "exp-item": self.item().pk, "exp-category": "materials", "exp-stage": stage.pk,
            "exp-date": "2026-12-02", "exp-method": "cash", "exp-description": "طوب"})
        e = Expense.objects.get()
        self.assertEqual((e.amount, e.stage), (120000, stage))
        self.assertEqual(services.project_summary(self.project_a)["net"], -120000)

    def test_stage_from_another_project_is_rejected(self):
        self.login(self.engineer)
        r = self.client.post("/transactions/expense/new/", {
            "exp-amount": "100", "exp-project": self.project_a.pk, "exp-item": self.item().pk, "exp-category": "materials",
            "exp-stage": self.project_b.stages.first().pk, "exp-date": "2026-12-02", "exp-method": "cash"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Expense.objects.exists())

    def test_invalid_amount_and_receipt(self):
        self.login(self.engineer)
        from django.core.files.uploadedfile import SimpleUploadedFile
        r = self.client.post("/transactions/payment/new/", {"pay-amount": "0", "pay-project": self.project_a.pk, "pay-payment_type": "other",
                                                             "pay-date": "2026-12-01", "pay-method": "cash",
                                                             "pay-receipt": SimpleUploadedFile("x.exe", b"MZ")})
        self.assertIn("amount", r.context["form"].errors)
        self.assertIn("receipt", r.context["form"].errors)
        self.assertFalse(Payment.objects.exists())

    def test_edit_and_delete_transaction(self):
        p = self.pay(self.project_a, 1000)
        self.login(self.engineer)
        self.client.post(f"/transactions/payment/{p.pk}/edit/", {"pay-amount": "2500", "pay-project": self.project_a.pk, "pay-payment_type": "other", "pay-date": "2026-12-01", "pay-method": "cash"})
        p.refresh_from_db()
        self.assertEqual(p.amount, 2500)
        self.client.post(f"/transactions/payment/{p.pk}/delete/")
        self.assertFalse(Payment.objects.exists())

    def test_transaction_filters(self):
        self.pay(self.project_a, 1000, date=date(2026, 7, 1))
        self.spend(self.project_b, 500, date=date(2026, 9, 1), category=Expense.Category.LABOR)
        self.spend(self.project_b, 700, date=date(2026, 9, 5), category=Expense.Category.MATERIALS)
        self.login(self.engineer)
        get = lambda q: self.client.get("/transactions/" + q).context["count"]
        self.assertEqual(get(""), 3)
        self.assertEqual(get("?kind=in"), 1)
        self.assertEqual(get(f"?project={self.project_b.pk}"), 2)
        self.assertEqual(get("?category=out:labor"), 1)
        self.assertEqual(get("?date_from=2026-09-02"), 1)
        self.assertEqual(get("?date_to=2026-08-01"), 1)

    def test_unknown_kind_is_404(self):
        self.login(self.engineer)
        self.assertEqual(self.client.get("/transactions/refund/new/").status_code, 404)

    def test_dashboard_reflects_new_records(self):
        self.login(self.engineer)
        before = self.client.get("/dashboard/").context["summary"]["balance"]
        self.pay(self.project_a, 5000)
        self.spend(self.project_a, 2000)
        after = self.client.get("/dashboard/").context["summary"]["balance"]
        self.assertEqual(after - before, 3000)
