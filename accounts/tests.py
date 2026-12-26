from accounts.models import User
from accounts.utils import base_username, generate_password, suggest_username
from projects.tests_base import DecorTestCase


class LoginTests(DecorTestCase):
    def test_engineer_login_opens_dashboard(self):
        r = self.client.post("/login/", {"username": "ENG", "password": self.password, "remember": "on"})
        self.assertRedirects(r, "/", fetch_redirect_response=False)
        self.assertRedirects(self.client.get("/"), "/dashboard/")
        self.assertContains(self.client.get("/dashboard/"), "رصيد الشركة")

    def test_client_login_opens_portal(self):
        self.client.post("/login/", {"username": "clienta", "password": self.password})
        self.assertRedirects(self.client.get("/"), "/me/")
        self.assertContains(self.client.get("/me/"), "شقة أ")

    def test_wrong_password_shows_error(self):
        r = self.client.post("/login/", {"username": "eng", "password": "nope"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "اسم المستخدم أو كلمة المرور غير صحيحة")

    def test_inactive_client_cannot_log_in(self):
        self.client_a.is_active = False
        self.client_a.save()
        r = self.client.post("/login/", {"username": "clienta", "password": self.password})
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_without_remember_session_ends_with_browser(self):
        self.client.post("/login/", {"username": "eng", "password": self.password})
        self.assertTrue(self.client.session.get_expire_at_browser_close())

    def test_logout(self):
        self.login(self.engineer)
        self.client.post("/logout/")
        self.assertRedirects(self.client.get("/dashboard/"), "/login/?next=/dashboard/")

    def test_logout_requires_post(self):
        self.login(self.engineer)
        self.assertEqual(self.client.get("/logout/").status_code, 405)

    def test_unsafe_next_is_ignored(self):
        r = self.client.post("/login/", {"username": "eng", "password": self.password, "next": "https://evil.example/"})
        self.assertRedirects(r, "/", fetch_redirect_response=False)


class UsernameTests(DecorTestCase):
    def test_suggestions(self):
        self.assertEqual(base_username("Ahmed Darwesh"), "ahmeddarwesh")
        self.assertEqual(base_username("أحمد درويش"), "ahmeddarwish")
        self.assertEqual(base_username("د. هالة السيد"), "halaelsayed")

    def test_duplicate_gets_number(self):
        User.objects.create(username="ahmeddarwesh", full_name="x")
        self.assertEqual(suggest_username("Ahmed Darwesh"), "ahmeddarwesh2")

    def test_password_is_random_and_not_the_name(self):
        a, b = generate_password(), generate_password()
        self.assertNotEqual(a, b)
        self.assertGreaterEqual(len(a), 11)
        self.assertNotIn("ahmed", a.lower())


class ClientManagementTests(DecorTestCase):
    def test_reset_password_shows_new_one_once(self):
        self.login(self.engineer)
        r = self.client.post(f"/clients/{self.client_a.pk}/reset-password/", follow=True)
        creds = r.context["credentials"]
        self.assertEqual(creds["username"], "clienta")
        self.client_a.refresh_from_db()
        self.assertTrue(self.client_a.check_password(creds["password"]))
        self.assertFalse(self.client_a.check_password(self.password))
        self.assertIsNone(self.client.get(f"/clients/{self.client_a.pk}/").context["credentials"])

    def test_edit_client_and_reject_duplicate_username(self):
        self.login(self.engineer)
        r = self.client.post(f"/clients/{self.client_a.pk}/edit/", {"full_name": "عميل جديد", "username": "clientb", "is_active": "on"})
        self.assertContains(r, "مستخدم بالفعل")
        r = self.client.post(f"/clients/{self.client_a.pk}/edit/", {"full_name": "عميل جديد", "username": "clienta.new", "is_active": "on"})
        self.client_a.refresh_from_db()
        self.assertEqual(self.client_a.username, "clienta.new")

    def test_client_cannot_manage_clients(self):
        self.login(self.client_a)
        self.assertEqual(self.client.get("/clients/").status_code, 403)
        self.assertEqual(self.client.post(f"/clients/{self.client_b.pk}/reset-password/").status_code, 403)

    def test_password_change(self):
        self.login(self.client_a)
        r = self.client.post("/account/password/", {"old_password": self.password, "new_password1": "Shiny-New-Pass-9", "new_password2": "Shiny-New-Pass-9"})
        self.assertRedirects(r, "/", fetch_redirect_response=False)
        self.client_a.refresh_from_db()
        self.assertTrue(self.client_a.check_password("Shiny-New-Pass-9"))
