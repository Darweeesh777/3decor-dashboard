from accounts.models import User
from finance.services import project_summary
from projects.models import Project
from projects.tests_base import DecorTestCase, png


class ProjectCreationTests(DecorTestCase):
    def form(self, **kw):
        data = {
            "name": "شقة القاهرة الجديدة", "address": "القاهرة الجديدة", "area": "180", "contract_value": "500,000",
            "start_date": "2026-12-01", "expected_end_date": "2027-06-01", "status": "new",
            "fee_type": "fixed", "client_mode": "new", "client_full_name": "Ahmed Darwesh", "client_username": "", "client_phone": "",
            "create_schedule": "on",
        }
        data.update(kw)
        return data

    def test_creates_project_and_client_account_in_one_step(self):
        self.login(self.engineer)
        r = self.client.post("/projects/new/", self.form(cover_image=png()), follow=True)
        project = Project.objects.get(name="شقة القاهرة الجديدة")
        self.assertRedirects(r, f"/projects/{project.pk}/")
        client = project.client
        self.assertEqual(client.username, "ahmeddarwesh")
        self.assertEqual(client.role, User.Role.CLIENT)
        self.assertEqual(project.contract_value, 500000)
        self.assertEqual(project.stages.count(), 8)
        self.assertEqual(sum(i.amount for i in project.installments.all()), 500000)
        self.assertTrue(project.cover_image)
        creds = r.context["credentials"]
        self.assertEqual(creds["username"], "ahmeddarwesh")
        self.assertContains(r, creds["password"])
        # the client can log in immediately with the shown password
        self.client.logout()
        self.client.post("/login/", {"username": "ahmeddarwesh", "password": creds["password"]})
        self.assertContains(self.client.get("/me/"), "شقة القاهرة الجديدة")

    def test_duplicate_username_is_suggested_or_rejected(self):
        User.objects.create(username="ahmeddarwesh", full_name="x")
        self.login(self.engineer)
        self.client.post("/projects/new/", self.form())
        self.assertEqual(Project.objects.get(name="شقة القاهرة الجديدة").client.username, "ahmeddarwesh2")
        r = self.client.post("/projects/new/", self.form(name="ثاني", client_username="clienta"))
        self.assertContains(r, "مستخدم بالفعل")
        self.assertFalse(Project.objects.filter(name="ثاني").exists())

    def test_existing_client(self):
        self.login(self.engineer)
        self.client.post("/projects/new/", self.form(client_mode="existing", existing_client=self.client_a.pk))
        self.assertEqual(Project.objects.get(name="شقة القاهرة الجديدة").client, self.client_a)

    def test_area_and_address_are_optional(self):
        self.login(self.engineer)
        self.client.post("/projects/new/", self.form(area="", address="", client_mode="existing", existing_client=self.client_b.pk))
        p = Project.objects.get(name="شقة القاهرة الجديدة")
        self.assertEqual((p.area, p.address), (None, ""))
        self.assertContains(self.client.get(p.get_absolute_url()), "لم تُحدد")
        for url in ("/projects/", "/dashboard/", f"/projects/{p.pk}/edit/"):
            self.assertEqual(self.client.get(url).status_code, 200)
        self.login(self.client_b)
        r = self.client.get(f"/me/?p={p.pk}")
        self.assertNotContains(r, "None")
        self.assertNotContains(r, "المساحة")

    def test_contract_value_is_optional(self):
        self.login(self.engineer)
        self.client.post("/projects/new/", self.form(contract_value="", client_mode="existing", existing_client=self.client_b.pk))
        p = Project.objects.get(name="شقة القاهرة الجديدة")
        self.assertEqual((p.contract_value, p.installments.count(), [s.budget for s in p.stages.all()]), (None, 0, [0] * 8))
        p.stages.filter(order__lt=4).update(status="done")
        self.assertEqual(p.suggested_progress(), 50)
        self.pay(p, 7000)
        self.spend(p, 2500, stage=p.stages.first())
        s = project_summary(p)
        self.assertEqual((s["remaining"], s["paid_pct"], s["net"]), (None, None, 4500))
        for url in ("/projects/", "/projects/?view=table", f"/projects/{p.pk}/", f"/projects/{p.pk}/?tab=transactions", f"/projects/{p.pk}/edit/", "/dashboard/"):
            self.assertEqual(self.client.get(url).status_code, 200, url)
        r = self.client.get(f"/projects/{p.pk}/")
        for wrong in ("المتبقي على العميل", "فوق الميزانية", "سعر المتر", "None"):
            self.assertNotContains(r, wrong)
        # the other project of the same client still counts: 900,000 agreed, nothing paid on it
        totals = self.client.get(f"/clients/{self.client_b.pk}/").context["totals"]
        self.assertEqual((totals["contract"], totals["collected"], totals["remaining"]), (900000, 7000, 900000))
        self.login(self.client_b)
        for url in (f"/me/?p={p.pk}", f"/me/payments/?p={p.pk}"):
            r = self.client.get(url)
            self.assertContains(r, "7,000")
            for wrong in ("قيمة العقد", "من قيمة التعاقد", "المتبقي", "سددت كل الدفعات", "None"):
                self.assertNotContains(r, wrong, msg_prefix=url)

    def test_validation(self):
        self.login(self.engineer)
        r = self.client.post("/projects/new/", self.form(name="", area="abc", contract_value="-5", client_full_name="", expected_end_date="2026-01-01"))
        f = r.context["form"]
        for field in ("name", "area", "contract_value", "client_full_name", "expected_end_date"):
            self.assertIn(field, f.errors)
        self.assertFalse(User.objects.filter(username="").exists())


class ProjectManagementTests(DecorTestCase):
    def test_edit_project(self):
        self.login(self.engineer)
        stages = list(self.project_a.stages.all())
        data = {"name": "شقة أ معدلة", "client": self.client_a.pk, "address": "الشيخ زايد", "area": "200", "contract_value": "600000",
                "start_date": "2026-06-01", "expected_end_date": "2027-02-01", "status": "in_progress", "progress": "55", "notes": "",
                "stages-TOTAL_FORMS": str(len(stages) + 1), "stages-INITIAL_FORMS": str(len(stages)), "stages-MIN_NUM_FORMS": "0", "stages-MAX_NUM_FORMS": "1000"}
        for i, s in enumerate(stages):
            data.update({f"stages-{i}-id": s.pk, f"stages-{i}-name": s.name, f"stages-{i}-budget": "1000", f"stages-{i}-order": i})
        data[f"stages-{len(stages)}-name"] = ""
        r = self.client.post(f"/projects/{self.project_a.pk}/edit/", data)
        self.assertRedirects(r, f"/projects/{self.project_a.pk}/")
        self.project_a.refresh_from_db()
        self.assertEqual((self.project_a.name, self.project_a.progress, self.project_a.contract_value), ("شقة أ معدلة", 55, 600000))
        self.assertTrue(all(s.budget == 1000 for s in self.project_a.stages.all()))

    def test_update_progress(self):
        self.login(self.engineer)
        self.client.post(f"/projects/{self.project_a.pk}/progress/", {"progress": "100"})
        self.project_a.refresh_from_db()
        self.assertEqual(self.project_a.progress, 100)
        self.assertEqual(self.project_a.status, Project.Status.COMPLETED)
        r = self.client.post(f"/projects/{self.project_a.pk}/progress/", {"progress": "150"}, follow=True)
        self.assertContains(r, "من 0 إلى 100")

    def test_search_and_filter(self):
        self.project_b.status = Project.Status.ON_HOLD
        self.project_b.save()
        self.login(self.engineer)
        r = self.client.get("/projects/?q=شقة أ")
        self.assertEqual(list(r.context["projects"]), [self.project_a])
        r = self.client.get("/projects/?status=on_hold")
        self.assertEqual(list(r.context["projects"]), [self.project_b])
        r = self.client.get("/projects/?q=clientb")
        self.assertEqual(list(r.context["projects"]), [self.project_b])

    def test_upload_images_and_installments(self):
        self.login(self.engineer)
        self.client.post(f"/projects/{self.project_a.pk}/images/", {"images": [png("a.png"), png("b.png")], "caption": "المطبخ", "shared_with_client": "on"})
        self.assertEqual(self.project_a.images.count(), 2)
        r = self.client.post(f"/projects/{self.project_a.pk}/images/", {"images": [SimpleText()]}, follow=True)
        self.assertEqual(self.project_a.images.count(), 2)
        n = self.project_a.installments.count()
        self.client.post(f"/projects/{self.project_a.pk}/installments/", {"amount": "10,000", "due_date": "2027-03-01"})
        self.assertEqual(self.project_a.installments.count(), n + 1)


def SimpleText():
    from django.core.files.uploadedfile import SimpleUploadedFile
    return SimpleUploadedFile("notes.txt", b"hello", content_type="text/plain")
