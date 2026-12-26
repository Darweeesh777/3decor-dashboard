from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """One login for everybody. `role` decides between the engineer workspace and the client portal."""

    class Role(models.TextChoices):
        ENGINEER = "engineer", "مهندس"
        CLIENT = "client", "عميل"

    role = models.CharField("نوع الحساب", max_length=16, choices=Role.choices, default=Role.CLIENT)
    full_name = models.CharField("الاسم بالكامل", max_length=150)
    phone = models.CharField("رقم الهاتف", max_length=32, blank=True)
    notes = models.TextField("ملاحظات", blank=True)
    is_demo = models.BooleanField("بيانات تجريبية", default=False, help_text="سجلات التطوير فقط")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["full_name"]
        verbose_name = "مستخدم"
        verbose_name_plural = "المستخدمون"

    def __str__(self):
        return self.full_name or self.username

    @property
    def is_engineer(self):
        return self.role == self.Role.ENGINEER

    @property
    def is_client(self):
        return self.role == self.Role.CLIENT

    @property
    def display_name(self):
        return self.full_name or self.username

    @property
    def first_name_ar(self):
        """First word of the name without a title such as أ. / د. / م."""
        words = [w for w in (self.full_name or self.username).split() if not w.endswith(".")]
        return words[0] if words else self.username

    @property
    def initials(self):
        words = [w for w in (self.full_name or self.username).split() if not w.endswith(".")]
        return "".join(w[0] for w in words[:2]) or "؟"
