from datetime import datetime, timezone as tz
from decimal import Decimal
from unittest import mock

from django.core.files.storage import default_storage

from accounts.models import User
from projects.tests_base import DecorTestCase, png

from .activity import create_transaction, delete_transaction, update_transaction
from .models import ActivityLog, ActivityLogError, Expense, Payment

URL = "/transactions/activity/"


class ActivityTestCase(DecorTestCase):
    def setUp(self):
        super().setUp()
        self.login(self.engineer)

    def expense_data(self, **kw):
        return {f"exp-{k}": v for k, v in {
            "amount": "3,500", "project": self.project_a.pk, "item": self.item().pk, "category": "materials", "date": "2026-12-20",
            "method": "cash", "description": "أسمنت ورمل", "notes": "", **kw}.items()}

    def add_expense(self, **kw):
        self.assertEqual(self.client.post("/transactions/expense/new/", self.expense_data(**kw)).status_code, 302)
        return Expense.objects.latest("pk")


class RecordingTests(ActivityTestCase):
    def test_create_is_logged(self):
        e = self.add_expense()
        log = ActivityLog.objects.get()
        self.assertEqual((log.action, log.kind, log.object_id, log.user, log.project), ("create", "expense", e.pk, self.engineer, self.project_a))
        self.assertEqual(log.old_values, {})
        self.assertEqual(log.new_values["amount"], "3500.00")
        self.assertEqual(log.new_values["category"], "خامات")
        self.assertEqual(log.new_values["date"], "2026-12-20")

    def test_payment_create_is_logged(self):
        self.client.post("/transactions/payment/new/", {"pay-amount": "50000", "pay-project": self.project_a.pk,
                         "pay-payment_type": "installment", "pay-date": "2026-12-20", "pay-method": "bank"})
        log = ActivityLog.objects.get()
        self.assertEqual((log.kind, log.new_values["amount"], log.new_values["method"]), ("payment", "50000.00", "تحويل بنكي"))

    def test_edit_logs_only_changed_fields_with_old_and_new(self):
        e = self.add_expense()
        self.client.post(f"/transactions/expense/{e.pk}/edit/", self.expense_data(amount="4,000", category="labor"))
        log = ActivityLog.objects.first()
        self.assertEqual(log.action, "update")
        self.assertEqual(log.old_values, {"amount": "3500.00", "category": "خامات"})
        self.assertEqual(log.new_values, {"amount": "4000.00", "category": "مصنعية"})

    def test_saving_without_changes_logs_nothing(self):
        e = self.add_expense()
        self.client.post(f"/transactions/expense/{e.pk}/edit/", self.expense_data())
        self.assertEqual(ActivityLog.objects.count(), 1)

    def test_rejected_form_logs_nothing(self):
        self.client.post("/transactions/expense/new/", self.expense_data(amount="0"))
        self.assertEqual(ActivityLog.objects.count(), 0)

    def test_delete_keeps_the_old_values_and_removes_the_file(self):
        e = self.add_expense(receipt=png("r.png"))
        name = e.receipt.name
        self.assertTrue(default_storage.exists(name))
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(f"/transactions/expense/{e.pk}/delete/")
        self.assertFalse(Expense.objects.filter(pk=e.pk).exists())
        self.assertFalse(default_storage.exists(name))
        log = ActivityLog.objects.first()
        self.assertEqual((log.action, log.object_id, log.new_values), ("delete", e.pk, {}))
        self.assertEqual(log.old_values["amount"], "3500.00")
        self.assertEqual(log.old_values["description"], "أسمنت ورمل")

    def test_change_is_undone_if_it_cannot_be_logged(self):
        e = self.spend(self.project_a, 100)
        with mock.patch("finance.activity._log", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                create_transaction(Expense(project=self.project_a, amount=Decimal(5), date=e.date), self.engineer)
            e.amount = Decimal(999)
            with self.assertRaises(RuntimeError):
                update_transaction(e, self.engineer)
            with self.assertRaises(RuntimeError):
                delete_transaction(e, self.engineer)
        self.assertEqual(Expense.objects.get().amount, Decimal(100))

    def test_removing_a_stage_is_logged_on_its_expenses(self):
        stage = self.project_a.stages.first()
        e = self.spend(self.project_a, 100, stage=stage)
        p, stages = self.project_a, list(self.project_a.stages.all())
        data = {"name": p.name, "client": p.client_id, "address": p.address, "area": "180", "contract_value": "500000",
                "start_date": "2026-06-01", "expected_end_date": "2027-02-01", "status": p.status, "progress": "40", "notes": "",
                "stages-TOTAL_FORMS": len(stages), "stages-INITIAL_FORMS": len(stages)}
        for i, s in enumerate(stages):
            data |= {f"stages-{i}-id": s.pk, f"stages-{i}-name": s.name, f"stages-{i}-budget": s.budget, f"stages-{i}-order": i}
        data["stages-0-DELETE"] = "on"
        self.assertEqual(self.client.post(f"/projects/{p.pk}/edit/", data).status_code, 302)
        e.refresh_from_db()
        self.assertIsNone(e.stage)
        log = ActivityLog.objects.get()
        self.assertEqual((log.object_id, log.old_values, log.new_values), (e.pk, {"stage": stage.name}, {"stage": ""}))


class ImmutabilityTests(ActivityTestCase):
    def test_entries_cannot_be_changed_or_deleted(self):
        self.add_expense()
        log = ActivityLog.objects.get()
        log.user_name = "شخص آخر"
        for attempt in (log.save, log.delete, ActivityLog.objects.all().delete, lambda: ActivityLog.objects.update(user_name="x"),
                        lambda: ActivityLog.objects.bulk_update([log], ["user_name"])):
            with self.assertRaises(ActivityLogError):
                attempt()
        self.assertEqual(ActivityLog.objects.get().user_name, self.engineer.display_name)

    def test_page_is_read_only(self):
        self.assertEqual(self.client.post(URL).status_code, 405)
        self.assertEqual(self.client.delete(URL).status_code, 405)

    def test_entry_survives_deleted_user(self):
        other = self.make_user("eng2", "م. سابق", User.Role.ENGINEER)
        create_transaction(Expense(project=self.project_a, amount=Decimal(5), date="2026-12-01"), other)
        Expense.objects.all().delete()
        other.delete()
        log = ActivityLog.objects.get()
        self.assertIsNone(log.user)
        self.assertContains(self.client.get(URL), "م. سابق")


class PageTests(ActivityTestCase):
    def test_only_engineers(self):
        self.login(self.client_a)
        self.assertEqual(self.client.get(URL).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(URL).status_code, 302)

    def test_client_pages_never_link_to_it(self):
        self.login(self.client_a)
        self.assertNotContains(self.client.get("/me/"), URL)

    def count(self, **params):
        r = self.client.get(URL, params)
        self.assertEqual(r.status_code, 200)
        return r.context["count"]

    def test_filters(self):
        other = self.make_user("eng2", "م. آخر", User.Role.ENGINEER)
        e = self.add_expense(description="أول")
        create_transaction(Payment(project=self.project_b, amount=Decimal(9), date="2026-12-01"), other)
        self.assertEqual(self.count(), 2)
        self.assertEqual(self.count(project=self.project_b.pk), 1)
        self.assertEqual(self.count(user=other.pk), 1)
        self.assertEqual(self.count(user=other.pk, project=self.project_a.pk), 0)
        # moving a record between projects shows under both
        self.client.post(f"/transactions/expense/{e.pk}/edit/", self.expense_data(project=self.project_b.pk, description="أول"))
        self.assertEqual(self.count(project=self.project_a.pk), 2)
        self.assertEqual(self.count(project=self.project_b.pk), 2)

    def test_date_filter_uses_cairo_time(self):
        # 23:30 UTC on 1 December is already 2 December in Cairo
        with mock.patch("django.utils.timezone.now", return_value=datetime(2026, 12, 1, 23, 30, tzinfo=tz.utc)):
            create_transaction(Expense(project=self.project_a, amount=Decimal(5), date="2026-12-01"), self.engineer)
        self.assertEqual(self.count(date_from="2026-12-02", date_to="2026-12-02"), 1)
        self.assertEqual(self.count(date_to="2026-12-01"), 0)

    def test_bad_filter_shows_an_error_not_everything(self):
        self.add_expense()
        self.assertEqual(self.count(project="999999"), 0)

    def test_shows_old_and_new_and_escapes_text(self):
        e = self.add_expense(description="<script>x</script>")
        self.client.post(f"/transactions/expense/{e.pk}/edit/", self.expense_data(amount="4000.50", description="رمل"))
        r = self.client.get(URL)
        self.assertContains(r, "3,500")
        self.assertContains(r, "4,000.50")
        self.assertNotContains(r, "<script>x</script>")

    def test_paging(self):
        for i in range(31):
            create_transaction(Expense(project=self.project_a, amount=Decimal(i + 1), date="2026-12-01"), self.engineer)
        self.assertEqual(len(self.client.get(URL).context["entries"]), 30)
        self.assertEqual(len(self.client.get(URL, {"page": 2}).context["entries"]), 1)
