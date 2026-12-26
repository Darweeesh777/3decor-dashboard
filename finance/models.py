import uuid
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile
from django.core.validators import MinValueValidator
from django.db import models
from PIL import Image

from projects.models import MAX_UPLOAD_MB, Project, Stage

RECEIPT_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".pdf"}


def validate_receipt(f):
    if Path(f.name).suffix.lower() not in RECEIPT_EXTS:
        raise ValidationError("الإيصال يجب أن يكون صورة أو ملف PDF.")
    if f.size > MAX_UPLOAD_MB * 1024 * 1024:
        raise ValidationError(f"حجم الإيصال أكبر من {MAX_UPLOAD_MB} ميجابايت.")
    new = f if isinstance(f, UploadedFile) else getattr(f, "_file", None)
    if isinstance(new, UploadedFile) and not _is_what_it_says(new):
        raise ValidationError("الملف مش صورة سليمة ولا PDF. جرّب صورة تانية.")


def _is_what_it_says(f):
    """The name ends in .jpg or .pdf; check that the content is really that."""
    try:
        f.seek(0)
        if f.name.lower().endswith(".pdf"):
            return b"%PDF" in f.read(1024)
        with Image.open(f, formats=("JPEG", "PNG", "WEBP")) as im:
            im.verify()
        return True
    except Exception:  # Pillow raises many kinds of errors for broken files
        return False
    finally:
        f.seek(0)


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
    source_text = models.TextField("النص الأصلي", blank=True, editable=False, help_text="ما كتبه المهندس في الإدخال السريع")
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


class ExpenseItem(models.Model):
    """What the work is (بند): سباكة، كهرباء، دهانات... The engineer edits the list."""

    LAST = 999  # "أخرى" stays at the end of the list

    name = models.CharField("البند", max_length=60, unique=True, error_messages={"unique": "البند ده موجود."})
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "name"]

    def __str__(self):
        return self.name


class ItemPhrase(models.Model):
    """A suggested description (بيان) to tap instead of typing. Without an item it is suggested for all of them."""

    item = models.ForeignKey(ExpenseItem, on_delete=models.CASCADE, null=True, blank=True, related_name="phrases")
    text = models.CharField("البيان", max_length=80)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return self.text


class Expense(Transaction):
    """Money the company spent on a project. Never shown to clients."""

    class Category(models.TextChoices):
        MATERIALS = "materials", "خامات"
        LABOR = "labor", "مصنعية"
        TRANSPORT = "transport", "نقل"
        EQUIPMENT = "equipment", "معدات"
        OTHER = "other", "أخرى"

    project = models.ForeignKey(Project, verbose_name="المشروع", on_delete=models.PROTECT, related_name="expenses")
    # Empty only on expenses recorded before items existed; the forms require it for new ones.
    item = models.ForeignKey(ExpenseItem, verbose_name="البند", on_delete=models.PROTECT, null=True, blank=True, related_name="expenses")
    category = models.CharField("النوع", max_length=16, choices=Category.choices, default=Category.MATERIALS)
    stage = models.ForeignKey(Stage, verbose_name="المرحلة", on_delete=models.SET_NULL, null=True, blank=True, related_name="expenses")

    kind = "out"

    class Meta(Transaction.Meta):
        verbose_name = "مصروف"

    @property
    def label(self):
        return self.description or (self.item.name if self.item_id else self.get_category_display())

    @property
    def category_label(self):
        return f"{self.item.name} · {self.get_category_display()}" if self.item_id else self.get_category_display()

    def clean(self):
        if self.stage_id and self.project_id and self.stage.project_id != self.project_id:
            raise ValidationError({"stage": "المرحلة لا تتبع هذا المشروع."})


class CategoryKeyword(models.Model):
    """A word that tells quick entry the item and the category of an expense: سباك → سباكة، مصنعية.

    Either may be empty: "خامات" fits any item, and "كهرباء" may be materials or labor.
    """

    word = models.CharField("الكلمة", max_length=40)
    key = models.CharField(max_length=40, unique=True, editable=False)  # normalized spelling
    item = models.ForeignKey(ExpenseItem, verbose_name="البند", on_delete=models.SET_NULL, null=True, blank=True, related_name="keywords")
    category = models.CharField("النوع", max_length=16, choices=Expense.Category.choices, blank=True)

    class Meta:
        ordering = ["category", "word"]

    def __str__(self):
        return self.word


class QuickEntrySubmission(models.Model):
    """One confirmed quick entry. The unique token makes a second press of "تأكيد" save nothing."""

    token = models.UUIDField(unique=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)


class CompanySettings(models.Model):
    opening_balance = models.DecimalField("رصيد افتتاحي", max_digits=14, decimal_places=2, default=0)
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class ActivityLogError(Exception):
    """Raised by any attempt to change or remove an activity history entry."""


class ActivityLogQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ActivityLogError("سجل النشاط للقراءة فقط.")

    def delete(self):
        raise ActivityLogError("سجل النشاط للقراءة فقط.")

    def bulk_update(self, *args, **kwargs):
        raise ActivityLogError("سجل النشاط للقراءة فقط.")


class ActivityLog(models.Model):
    """One create, edit or delete of a payment or expense. Written once by finance/activity.py, never changed.

    Names are stored as text next to the links, so an entry stays readable after its user or project is gone.
    """

    class Action(models.TextChoices):
        CREATE = "create", "إضافة"
        UPDATE = "update", "تعديل"
        DELETE = "delete", "حذف"

    class Kind(models.TextChoices):
        PAYMENT = "payment", "دفعة"
        EXPENSE = "expense", "مصروف"

    created_at = models.DateTimeField("الوقت", auto_now_add=True, db_index=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="المستخدم", on_delete=models.SET_NULL, null=True, related_name="+")
    user_name = models.CharField(max_length=150, blank=True)
    action = models.CharField("الإجراء", max_length=8, choices=Action.choices)
    kind = models.CharField("النوع", max_length=8, choices=Kind.choices)
    object_id = models.PositiveBigIntegerField()
    label = models.CharField("البيان", max_length=200)
    amount = models.DecimalField("المبلغ", max_digits=14, decimal_places=2)
    project = models.ForeignKey(Project, verbose_name="المشروع", on_delete=models.SET_NULL, null=True, related_name="+")
    project_name = models.CharField(max_length=160)
    # Set when an edit moved the record from one project to another, so it shows under both.
    previous_project = models.ForeignKey(Project, on_delete=models.SET_NULL, null=True, related_name="+")
    old_values = models.JSONField(default=dict)
    new_values = models.JSONField(default=dict)

    objects = ActivityLogQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "سجل نشاط"
        verbose_name_plural = "سجل النشاط"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ActivityLogError("سجل النشاط للقراءة فقط.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ActivityLogError("سجل النشاط للقراءة فقط.")

    @property
    def rows(self):
        """(field, label, old, new) in the order of the entry form."""
        from .activity import FIELDS, MODELS

        meta = MODELS[self.kind]._meta
        return [(n, meta.get_field(n).verbose_name, self.old_values.get(n, ""), self.new_values.get(n, ""))
                for n in FIELDS[self.kind] if n in self.old_values or n in self.new_values]
