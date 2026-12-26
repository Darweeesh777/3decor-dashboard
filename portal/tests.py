from finance.models import Expense
from projects.models import ProjectImage
from projects.tests_base import DecorTestCase, png


class ClientIsolationTests(DecorTestCase):
    def setUp(self):
        super().setUp()
        self.pay(self.project_a, 100000, description="دفعة العميل أ")
        self.pay(self.project_b, 222222, description="دفعة العميل ب")
        self.spend(self.project_a, 77777, description="تكلفة داخلية سرية")

    def test_each_client_sees_only_their_project(self):
        self.login(self.client_a)
        r = self.client.get("/me/")
        self.assertContains(r, "شقة أ")
        self.assertNotContains(r, "شقة ب")
        r = self.client.get("/me/payments/")
        self.assertContains(r, "دفعة العميل أ")
        self.assertNotContains(r, "222,222")
        self.login(self.client_b)
        self.assertContains(self.client.get("/me/"), "شقة ب")

    def test_client_cannot_open_another_project(self):
        self.login(self.client_a)
        self.assertEqual(self.client.get(f"/me/?p={self.project_b.pk}").status_code, 404)

    def test_no_expenses_or_net_for_clients(self):
        self.login(self.client_a)
        for url in ("/me/", "/me/payments/"):
            r = self.client.get(url)
            self.assertNotContains(r, "77,777")
            self.assertNotContains(r, "تكلفة داخلية")
            self.assertNotContains(r, "مصروف")
            self.assertNotIn("spent", r.context["s"])
            self.assertNotIn("net", r.context["s"])

    def allow(self, project, on=True):
        type(project).objects.filter(pk=project.pk).update(show_spending=on)

    def test_spending_page_is_closed_unless_allowed(self):
        self.login(self.client_a)
        self.assertEqual(self.client.get("/me/spending/").status_code, 404)
        self.assertNotContains(self.client.get("/me/"), "/me/spending/")
        self.client.logout()
        self.assertEqual(self.client.get("/me/spending/").status_code, 302)

    def test_spending_page_shows_only_safe_fields_of_own_project(self):
        self.allow(self.project_a)
        self.project_a.refresh_from_db()
        self.project_a.fee_type, self.project_a.fee_percent = "percent", 13
        self.project_a.save()
        e = self.spend(self.project_a, 23, item=self.item("رخام"), description="رخام المطبخ", notes="ملاحظة سرية", receipt=png("r.png"))
        self.spend(self.project_b, 5151, description="مصروف العميل ب")
        self.login(self.client_a)
        r = self.client.get("/me/spending/")
        for text in ("رخام المطبخ", "تكلفة داخلية سرية", "77,777", "77,800"):
            self.assertContains(r, text)
        for text in ("ملاحظة سرية", e.receipt.url, "13", "5,151", "مصروف العميل ب", "الإشراف"):
            self.assertNotContains(r, text)
        self.assertContains(self.client.get("/me/"), "/me/spending/")
        self.assertEqual(self.client.get(e.receipt.url).status_code, 404)
        self.assertEqual(self.client.get(f"/me/spending/?p={self.project_b.pk}").status_code, 404)

    def test_engineer_switches_the_spending_page(self):
        p = self.project_a
        data = {"name": p.name, "client": p.client_id, "start_date": "2026-06-01", "status": "in_progress", "progress": "40",
                "fee_type": "fixed", "stages-TOTAL_FORMS": "0", "stages-INITIAL_FORMS": "0"}
        self.login(self.engineer)
        for extra, expected in (({"show_spending": "on"}, True), ({}, False)):
            self.client.post(f"/projects/{p.pk}/edit/", {**data, **extra})
            p.refresh_from_db()
            self.assertEqual(p.show_spending, expected)
        self.assertEqual(self.client.get("/me/spending/").status_code, 403)

    def test_client_blocked_from_engineer_pages(self):
        self.login(self.client_a)
        for url in ("/dashboard/", "/projects/", f"/projects/{self.project_a.pk}/", "/transactions/", "/clients/",
                    f"/transactions/expense/{Expense.objects.get().pk}/", "/transactions/payment/new/"):
            self.assertEqual(self.client.get(url).status_code, 403, url)

    def test_engineer_cannot_open_client_portal(self):
        self.login(self.engineer)
        self.assertEqual(self.client.get("/me/").status_code, 403)

    def test_files_are_private(self):
        shared = ProjectImage.objects.create(project=self.project_a, image=png("s.png"), shared_with_client=True)
        hidden = ProjectImage.objects.create(project=self.project_a, image=png("h.png"), shared_with_client=False)
        other = ProjectImage.objects.create(project=self.project_b, image=png("o.png"), shared_with_client=True)
        receipt_exp = self.spend(self.project_a, 10, receipt=png("rcpt.png"))
        self.login(self.client_a)
        self.assertEqual(self.client.get(shared.image.url).status_code, 200)
        for f in (hidden.image, other.image, receipt_exp.receipt):
            self.assertEqual(self.client.get(f.url).status_code, 404, f.name)
        self.assertEqual(self.client.get("/files/../config/settings.py").status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get(shared.image.url).status_code, 302)
        self.login(self.engineer)
        self.assertEqual(self.client.get(hidden.image.url).status_code, 200)

    def test_client_without_project(self):
        from accounts.models import User
        lonely = self.make_user("lonely", "بدون مشروع", User.Role.CLIENT)
        self.login(lonely)
        self.assertContains(self.client.get("/me/"), "لا يوجد مشروع مرتبط بحسابك")
