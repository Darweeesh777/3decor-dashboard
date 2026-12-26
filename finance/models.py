import uuid
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models

from projects.models import MAX_UPLOAD_MB, Project, Stage

RECEIPT_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".pdf"}


def validate_receipt(f):
    if Path(f.name).suffix.lower() not in RECEIPT_EXTS:
        raise ValidationError("الإيصال يجب أن يكون صورة أو ملف PDF.")
    if f.size > MAX_UPLOAD_MB * 1024 * 1024:
        raise ValidationError(f"حجم الإيصال أكبر من {MAX_UPLOAD_MB} ميجابايت.")


def receipt_upload(instance, filename):
    return f"receipts/{instance.project_id}/{uuid.uuid4().hex[:12]}{Path(filename).suffix.lower()}"


class Method(models.TextChoices):
    CASH = "cash", "نقدي"
    BANK = "bank", "تحويل بنكي"
    CHEQUE = "cheque", "شيك"
    OTHER = "other", "أخرى"


class Transaction(models.Model):
    project = models.ForeignKey(Project, verbose_name="المشروع", on_delete=models.PROTECT)
    amount = models.DecimalField("المبلغ", max_digits=14, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    date = models.DateField("التاريخ")
    method = models.CharField("طريقة الدفع", max_length=16, choices=Method.choices, default=Method.CASH)
    description = models.CharField("البيان", max_length=200, blank=True)
    notes = models.TextField("ملاحظات", blank=True)
    receipt = models.FileField("الإيصال", upload_to=receipt_upload, blank=True, validators=[validate_receipt])
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True
        ordering = ["-date", "-id"]

    @property
    def receipt_is_pdf(self):
        return bool(self.receipt) and self.receipt.name.lower().endswith(".pdf")


class Payment(Transaction):
    """Money received from the client."""

    class Type(models.TextChoices):
        DEPOSIT = "deposit", "مقدم التعاقد"
        INSTALLMENT = "installment", "قسط"
        PROGRESS = "progress", "دفعة مرحلية"
        FINAL = "final", "الدفعة النهائية"
        OTHER = "other", "أخرى"

    project = models.ForeignKey(Project, verbose_name="المشروع", on_delete=models.PROTECT, related_name="payments")
    payment_type = models.CharField("نوع الدفعة", max_length=16, choices=Type.choices, default=Type.INSTALLMENT)

    kind = "in"

    class Meta(Transaction.Meta):
        verbose_name = "دفعة"

    @property
    def client(self):
        return self.project.client

    @property
    def label(self):
        return self.description or self.get_payment_type_display()

    @property
    def category_label(self):
        return self.get_payment_type_display()


class Expense(Transaction):
    """Money the company spent on a project. Never shown to clients."""

    class Category(models.TextChoices):
        MATERIALS = "materials", "خامات"
        LABOR = "labor", "مصنعية"
        TRANSPORT = "transport", "نقل"
        EQUIPMENT = "equipment", "معدات"
        OTHER = "other", "أخرى"

    project = models.ForeignKey(Project, verbose_name="المشروع", on_delete=models.PROTECT, related_name="expenses")
    category = models.CharField("التصنيف", max_length=16, choices=Category.choices, default=Category.MATERIALS)
    stage = models.ForeignKey(Stage, verbose_name="المرحلة", on_delete=models.SET_NULL, null=True, blank=True, related_name="expenses")

    kind = "out"

    class Meta(Transaction.Meta):
        verbose_name = "مصروف"

    @property
    def label(self):
        return self.description or self.get_category_display()

    @property
    def category_label(self):
        return self.get_category_display()

    def clean(self):
        if self.stage_id and self.project_id and self.stage.project_id != self.project_id:
            raise ValidationError({"stage": "المرحلة لا تتبع هذا المشروع."})


class CompanySettings(models.Model):
    opening_balance = models.DecimalField("رصيد افتتاحي", max_digits=14, decimal_places=2, default=0)
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj
