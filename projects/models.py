import uuid
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse

MAX_UPLOAD_MB = 10
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}

# Work stages from the approved design, with their default share of the build budget.
DEFAULT_STAGES = [
    ("مباني", 95), ("محارة", 160), ("تأسيس", 240), ("عزل", 60),
    ("أرضيات", 330), ("دهانات", 255), ("نجارة", 220), ("تسليم", 120),
]
BUDGET_SHARE_OF_CONTRACT = Decimal("0.80")
ORDINALS = ["الأولى", "الثانية", "الثالثة", "الرابعة", "الخامسة", "السادسة", "السابعة", "الثامنة", "التاسعة", "العاشرة"]


def validate_image(f):
    if Path(f.name).suffix.lower() not in IMAGE_EXTS:
        raise ValidationError("الصورة يجب أن تكون JPG أو PNG أو WEBP.")
    if f.size > MAX_UPLOAD_MB * 1024 * 1024:
        raise ValidationError(f"حجم الصورة أكبر من {MAX_UPLOAD_MB} ميجابايت.")


def project_upload(instance, filename):
    project_id = getattr(instance, "project_id", None) or getattr(instance, "pk", None) or "new"
    return f"projects/{project_id}/{uuid.uuid4().hex[:12]}{Path(filename).suffix.lower()}"


class Project(models.Model):
    class Status(models.TextChoices):
        NEW = "new", "جديد"
        IN_PROGRESS = "in_progress", "قيد التنفيذ"
        ON_HOLD = "on_hold", "متوقف"
        COMPLETED = "completed", "مكتمل"

    class Fee(models.TextChoices):
        PERCENT = "percent", "نسبة ربح"
        FIXED = "fixed", "مبلغ ثابت"

    name = models.CharField("اسم المشروع", max_length=160)
    client = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="العميل", on_delete=models.PROTECT,
        related_name="projects", limit_choices_to={"role": "client"},
    )
    address = models.CharField("العنوان", max_length=255, blank=True)
    area = models.DecimalField("المساحة (م²)", max_digits=8, decimal_places=1, null=True, blank=True, validators=[MinValueValidator(Decimal("1"))])
    # Optional: some projects have no agreed total. Then nothing is "remaining" and stages get no budget.
    contract_value = models.DecimalField("قيمة التعاقد", max_digits=14, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(Decimal("1"))])
    # How the company is paid. Internal: never shown to the client. Empty on projects created before the choice existed.
    fee_type = models.CharField("حساب الشركة", max_length=8, choices=Fee.choices, blank=True)
    fee_percent = models.DecimalField("نسبة الربح ٪", max_digits=5, decimal_places=2, null=True, blank=True,
                                      validators=[MinValueValidator(Decimal("0.01")), MaxValueValidator(100)])
    start_date = models.DateField("تاريخ البدء")
    expected_end_date = models.DateField("تاريخ التسليم المتوقع", null=True, blank=True)
    status = models.CharField("الحالة", max_length=16, choices=Status.choices, default=Status.NEW)
    progress = models.PositiveSmallIntegerField("نسبة التنفيذ", default=0, validators=[MaxValueValidator(100)])
    cover_image = models.ImageField("صورة الغلاف (التصميم المعتمد)", upload_to=project_upload, blank=True, validators=[validate_image])
    before_image = models.ImageField("صورة الموقع قبل البدء", upload_to=project_upload, blank=True, validators=[validate_image])
    model_raw = models.ImageField("مجسم الشقة قبل التشطيب", upload_to=project_upload, blank=True, validators=[validate_image])
    model_done = models.ImageField("مجسم الشقة بعد التشطيب", upload_to=project_upload, blank=True, validators=[validate_image])
    show_spending = models.BooleanField("العميل يشوف المصروفات", default=False)
    notes = models.TextField("ملاحظات", blank=True)
    is_demo = models.BooleanField(default=False)
    created_at = models.DateTimeField("تاريخ الإنشاء", auto_now_add=True)
    updated_at = models.DateTimeField("آخر تحديث", auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        verbose_name = "مشروع"
        verbose_name_plural = "المشروعات"

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("project_detail", args=[self.pk])

    @property
    def code(self):
        return f"3D-{self.pk:04d}" if self.pk else "—"

    def create_default_stages(self):
        total = sum(w for _, w in DEFAULT_STAGES)
        build_budget = (self.contract_value or 0) * BUDGET_SHARE_OF_CONTRACT
        for order, (name, weight) in enumerate(DEFAULT_STAGES):
            budget = (build_budget * weight / total / 500).quantize(Decimal("1")) * 500
            Stage.objects.create(project=self, name=name, budget=budget, order=order)

    def create_default_installments(self, shares=(25, 25, 20, 20, 10)):
        """Contract split into installments spread evenly from the start date to the expected delivery."""
        if not self.contract_value:
            return
        from datetime import timedelta

        start = self.start_date
        end = self.expected_end_date or (start + timedelta(days=30 * 8))
        span = max((end - start).days, len(shares))
        amounts = [(self.contract_value * s / 100).quantize(Decimal("1")) for s in shares]
        amounts[-1] += self.contract_value - sum(amounts)  # keep the total exact
        for i, amount in enumerate(amounts):
            due = start + timedelta(days=round(span * i / (len(shares) - 1))) if len(shares) > 1 else start
            Installment.objects.create(project=self, order=i, amount=amount, due_date=due)

    @property
    def current_stage(self):
        """The stages the engineer marked as under way; empty when none is."""
        names = [s.name for s in self.stages.all() if s.status == Stage.Status.DOING]
        return "، ".join(names[:-1]) + (" و" if len(names) > 1 else "") + names[-1] if names else ""

    def suggested_progress(self):
        """The share of finished stages (by budget, or equal without budgets), if the recorded progress contradicts it.

        Work under way may count for anything up to its whole share, so a progress inside that range gets no suggestion."""
        stages = list(self.stages.all())
        if not any(s.status != Stage.Status.TODO for s in stages):
            return None
        weights = [s.budget for s in stages]
        if not all(weights):  # a stage without a budget would count for nothing
            weights = [Decimal(1)] * len(stages)
        share = lambda *states: round(sum(w for s, w in zip(stages, weights) if s.status in states) / sum(weights) * 100)
        done, most = share(Stage.Status.DONE), share(Stage.Status.DONE, Stage.Status.DOING)
        return None if done <= self.progress <= most else done


class Stage(models.Model):
    class Status(models.TextChoices):
        TODO = "todo", "لسه"
        DOING = "doing", "شغالين"
        DONE = "done", "خلصت"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="stages")
    name = models.CharField("المرحلة", max_length=80)
    budget = models.DecimalField("الميزانية", max_digits=14, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    order = models.PositiveSmallIntegerField(default=0)
    status = models.CharField("الحالة", max_length=5, choices=Status.choices, default=Status.TODO)
    started_on = models.DateField("بدأت يوم", null=True, blank=True)
    finished_on = models.DateField("خلصت يوم", null=True, blank=True)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return self.name

    def set_status(self, status, today):
        """Move to a status and date the move. A date nobody recorded stays empty."""
        if status == self.status:
            return
        if status == self.Status.TODO:
            self.started_on = self.finished_on = None
        elif status == self.Status.DOING:
            self.started_on = self.started_on or (today if self.status == self.Status.TODO else None)
            self.finished_on = None
        else:
            self.finished_on = today
        self.status = status


class Installment(models.Model):
    """One row of the client's payment schedule. Paid status is derived from recorded payments."""

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="installments")
    order = models.PositiveSmallIntegerField(default=0)
    amount = models.DecimalField("المبلغ", max_digits=14, decimal_places=2, validators=[MinValueValidator(Decimal("1"))])
    due_date = models.DateField("تاريخ الاستحقاق")
    note = models.CharField("ملاحظة", max_length=160, blank=True)

    class Meta:
        ordering = ["order", "due_date", "id"]

    @property
    def label(self):
        return f"الدفعة {ORDINALS[self.order]}" if self.order < len(ORDINALS) else f"الدفعة {self.order + 1}"

    @property
    def ordinal(self):
        return ORDINALS[self.order] if self.order < len(ORDINALS) else str(self.order + 1)


class Room(models.Model):
    """A room of the apartment. The client opens it from its place on the model and sees its photos."""

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="rooms")
    name = models.CharField("اسم الغرفة", max_length=60)
    # Where its label sits on the apartment model, in %. Empty: the room is offered as a button under the model.
    x = models.FloatField(null=True, blank=True, validators=[MinValueValidator(0), MaxValueValidator(100)])
    y = models.FloatField(null=True, blank=True, validators=[MinValueValidator(0), MaxValueValidator(100)])
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]
        constraints = [models.UniqueConstraint(fields=["project", "name"], name="one_room_name_per_project")]

    def __str__(self):
        return self.name

    @property
    def placed(self):
        return self.x is not None and self.y is not None


class ProjectImage(models.Model):
    class Kind(models.TextChoices):
        BEFORE = "before", "قبل البدء"
        PROGRESS = "progress", "أثناء الشغل"
        DESIGN = "design", "التصميم"
        AFTER = "after", "بعد التسليم"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField("الصورة", upload_to=project_upload, validators=[validate_image])
    caption = models.CharField("الوصف", max_length=120, blank=True)
    shared_with_client = models.BooleanField("تظهر للعميل", default=True)
    room = models.ForeignKey(Room, verbose_name="الغرفة", on_delete=models.SET_NULL, null=True, blank=True, related_name="images")
    kind = models.CharField("نوع الصورة", max_length=8, choices=Kind.choices, blank=True)
    order = models.PositiveSmallIntegerField(default=0)  # the first photo of a room is its cover
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["order", "-created_at"]
