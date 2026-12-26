import io
import shutil
import tempfile
from datetime import date
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image

from accounts.models import User
from finance.models import Expense, ExpenseItem, Payment
from projects.models import Project

TEMP_MEDIA = tempfile.mkdtemp(prefix="3decor-test-media-")


def png(name="pic.png", size=(8, 6)):
    buf = io.BytesIO()
    Image.new("RGB", size, (255, 90, 31)).save(buf, "PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


@override_settings(MEDIA_ROOT=TEMP_MEDIA, PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class DecorTestCase(TestCase):
    password = "test-pass-12345"

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)

    def setUp(self):
        self.engineer = self.make_user("eng", "م. مهندس", User.Role.ENGINEER)
        self.client_a = self.make_user("clienta", "عميل أ", User.Role.CLIENT)
        self.client_b = self.make_user("clientb", "عميل ب", User.Role.CLIENT)
        self.project_a = self.make_project("شقة أ", self.client_a, 500000)
        self.project_b = self.make_project("شقة ب", self.client_b, 900000)

    def make_user(self, username, name, role):
        u = User(username=username, full_name=name, role=role)
        u.set_password(self.password)
        u.save()
        return u

    def make_project(self, name, client, contract):
        p = Project.objects.create(name=name, client=client, address="القاهرة الجديدة", area=Decimal(180),
                                   contract_value=Decimal(contract), start_date=date(2026, 6, 1),
                                   expected_end_date=date(2027, 2, 1), status=Project.Status.IN_PROGRESS, progress=40)
        p.create_default_stages()
        p.create_default_installments()
        return p

    def pay(self, project, amount, **kw):
        return Payment.objects.create(project=project, amount=Decimal(amount), date=kw.pop("date", date(2026, 7, 1)), **kw)

    def spend(self, project, amount, **kw):
        return Expense.objects.create(project=project, amount=Decimal(amount), date=kw.pop("date", date(2026, 7, 2)), **kw)

    def item(self, name="مباني"):
        return ExpenseItem.objects.get(name=name)

    def login(self, user):
        self.client.force_login(user)
