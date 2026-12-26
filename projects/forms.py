from django import forms
from django.utils import timezone
from django.forms import inlineformset_factory

from accounts.forms import clean_new_username
from accounts.models import User

from .fields import DateInput, MoneyField
from .models import Installment, Project, ProjectImage, Room, Stage, validate_image

IMAGE_ACCEPT = "image/jpeg,image/png,image/webp"


class ProjectBaseForm(forms.ModelForm):
    contract_value = MoneyField(label="قيمة التعاقد", required=False)
    fee_type = forms.ChoiceField(label="حساب الشركة", choices=Project.Fee.choices, widget=forms.RadioSelect,
                                 error_messages={"required": "اختر: نسبة ربح أو مبلغ ثابت."})
    fee_percent = MoneyField(label="نسبة الربح ٪", required=False, max_digits=5, max_value=100, error_messages={
        "invalid": "أدخل النسبة بالأرقام، مثال: 15", "min_value": "النسبة يجب أن تكون أكبر من صفر.", "max_value": "النسبة لا تزيد عن 100."})

    class Meta:
        model = Project
        fields = ["name", "address", "area", "contract_value", "fee_type", "fee_percent", "start_date", "expected_end_date",
                  "status", "progress", "show_spending",
                  "cover_image", "before_image", "model_raw", "model_done", "notes"]
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "مثال: شقة التجمع الخامس"}),
            "address": forms.TextInput(attrs={"placeholder": "الحي، المدينة"}),
            "area": forms.NumberInput(attrs={"inputmode": "decimal", "dir": "ltr", "min": 1, "step": "0.5"}),
            "start_date": DateInput(),
            "expected_end_date": DateInput(),
            "progress": forms.NumberInput(attrs={"min": 0, "max": 100, "dir": "ltr"}),
            "notes": forms.Textarea(attrs={"rows": 3}),
            **{f: forms.ClearableFileInput(attrs={"accept": IMAGE_ACCEPT}) for f in ("cover_image", "before_image", "model_raw", "model_done")},
        }
        error_messages = {
            "area": {"invalid": "أدخل المساحة بالأرقام.", "min_value": "المساحة يجب أن تكون 1 م² على الأقل."},
            "progress": {"max_value": "النسبة من 0 إلى 100."},
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["fee_type"].required = not self.instance.pk or bool(self.instance.fee_type)

    def clean(self):
        data = super().clean()
        if data.get("fee_type") == Project.Fee.PERCENT:
            if data.get("fee_percent") is None and "fee_percent" not in self.errors:
                self.add_error("fee_percent", "اكتب النسبة.")
        else:  # the hidden box does not count
            self.errors.pop("fee_percent", None)
            data["fee_percent"] = None
        start, end = data.get("start_date"), data.get("expected_end_date")
        if start and end and end < start:
            self.add_error("expected_end_date", "تاريخ التسليم يجب أن يكون بعد تاريخ البدء.")
        if data.get("status") == Project.Status.COMPLETED and data.get("progress") is not None and data["progress"] < 100:
            data["progress"] = 100
        return data


class ProjectCreateForm(ProjectBaseForm):
    client_mode = forms.ChoiceField(label="حساب العميل", choices=[("new", "عميل جديد (إنشاء حساب)"), ("existing", "عميل لديه حساب")],
                                    initial="new", widget=forms.RadioSelect)
    client_full_name = forms.CharField(label="اسم العميل بالكامل", max_length=150, required=False,
                                       widget=forms.TextInput(attrs={"placeholder": "مثال: أحمد درويش", "data-suggest": "1"}))
    client_username = forms.CharField(label="اسم المستخدم للعميل", max_length=40, required=False,
                                      widget=forms.TextInput(attrs={"dir": "ltr", "autocapitalize": "none", "spellcheck": "false", "placeholder": "ahmeddarwesh"}))
    client_phone = forms.CharField(label="هاتف العميل", max_length=32, required=False, widget=forms.TextInput(attrs={"dir": "ltr", "inputmode": "tel"}))
    existing_client = forms.ModelChoiceField(label="اختر العميل", queryset=User.objects.none(), required=False, empty_label="—")
    show_spending = forms.BooleanField(label="العميل يشوف المصروفات", required=False, initial=True)
    create_schedule = forms.BooleanField(label="إنشاء جدول دفعات (25٪ ، 25٪ ، 20٪ ، 20٪ ، 10٪) حتى التسليم", required=False, initial=True)

    class Meta(ProjectBaseForm.Meta):
        fields = [f for f in ProjectBaseForm.Meta.fields if f != "progress"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["existing_client"].queryset = User.objects.filter(role=User.Role.CLIENT, is_active=True)
        self.fields["existing_client"].label_from_instance = lambda u: f"{u.display_name} ({u.username})"

    def clean(self):
        data = super().clean()
        if data.get("client_mode") == "existing":
            if not data.get("existing_client"):
                self.add_error("existing_client", "اختر العميل.")
        else:
            if not (data.get("client_full_name") or "").strip():
                self.add_error("client_full_name", "اكتب اسم العميل.")
            username = data.get("client_username")
            if not username:
                from accounts.utils import suggest_username

                data["client_username"] = suggest_username(data.get("client_full_name") or "")
            else:
                try:
                    data["client_username"] = clean_new_username(username)
                except forms.ValidationError as e:
                    self.add_error("client_username", e)
        return data


class ProjectEditForm(ProjectBaseForm):
    class Meta(ProjectBaseForm.Meta):
        fields = ProjectBaseForm.Meta.fields[:3] + ["client"] + ProjectBaseForm.Meta.fields[3:]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["client"].queryset = User.objects.filter(role=User.Role.CLIENT)
        self.fields["client"].label_from_instance = lambda u: f"{u.display_name} ({u.username})"


class StageForm(forms.ModelForm):
    budget = MoneyField(label="الميزانية", min_value=0, required=False)

    class Meta:
        model = Stage
        fields = ["name", "budget", "order"]
        widgets = {"order": forms.HiddenInput()}

    def has_changed(self):
        # A blank "add stage" row (no name, no budget) is ignored even if its hidden order differs.
        if not self.instance.pk and not (self["name"].value() or "").strip() and not (self["budget"].value() or "").strip():
            return False
        return super().has_changed()

    def clean_budget(self):
        return self.cleaned_data.get("budget") or 0


class StageDatesForm(forms.ModelForm):
    class Meta:
        model = Stage
        fields = ["started_on", "finished_on"]

    def clean(self):
        d = super().clean()
        start, end, today = d.get("started_on"), d.get("finished_on"), timezone.localdate()
        if self.instance.status == Stage.Status.TODO and (start or end):
            raise forms.ValidationError("المرحلة لسه مابدأتش. اختار «شغالين» أو «خلصت» الأول.")
        if self.instance.status == Stage.Status.DOING and end:
            raise forms.ValidationError("المرحلة لسه شغالة. اختار «خلصت» الأول.")
        if (start and start > today) or (end and end > today):
            raise forms.ValidationError("التاريخ ماينفعش يكون بعد النهارده.")
        if start and end and end < start:
            raise forms.ValidationError("تاريخ النهاية لازم يكون بعد تاريخ البداية.")
        return d


StageFormSet = inlineformset_factory(Project, Stage, form=StageForm, extra=1, can_delete=True)


class InstallmentForm(forms.ModelForm):
    amount = MoneyField(label="المبلغ")

    class Meta:
        model = Installment
        fields = ["amount", "due_date", "note"]
        widgets = {"due_date": DateInput(), "note": forms.TextInput(attrs={"placeholder": "اختياري"})}


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.FileField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleFileInput(attrs={"accept": IMAGE_ACCEPT, "multiple": True}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single = super().clean
        files = data if isinstance(data, (list, tuple)) else [data]
        cleaned = [single(f, initial) for f in files if f]
        if not cleaned and self.required:
            raise forms.ValidationError("اختر صورة واحدة على الأقل.")
        for f in cleaned:
            validate_image(f)
            forms.ImageField(error_messages={"invalid_image": f"«{f.name}» مش صورة سليمة."}).clean(f)
        return cleaned


class ImageUploadForm(forms.Form):
    images = MultipleImageField(label="الصور")
    caption = forms.CharField(label="الوصف", max_length=120, required=False, widget=forms.TextInput(attrs={"placeholder": "مثال: المطبخ"}))
    room = forms.ModelChoiceField(label="الغرفة", queryset=Room.objects.none(), required=False, empty_label="من غير غرفة")
    kind = forms.ChoiceField(label="نوع الصورة", choices=[("", "من غير نوع")] + ProjectImage.Kind.choices, required=False)
    shared_with_client = forms.BooleanField(label="تظهر للعميل", required=False, initial=True)

    def __init__(self, *args, project, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["room"].queryset = project.rooms.all()


class ImageEditForm(forms.ModelForm):
    class Meta:
        model = ProjectImage
        fields = ["caption", "shared_with_client", "room", "kind"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["room"].queryset = self.instance.project.rooms.all()  # never a room of another project


class RoomForm(forms.ModelForm):
    class Meta:
        model = Room
        fields = ["name", "x", "y"]
        error_messages = {"name": {"required": "اكتب اسم الغرفة."}}

    def clean_name(self):
        name = " ".join(self.cleaned_data["name"].split())
        if self.instance.project.rooms.exclude(pk=self.instance.pk).filter(name=name).exists():
            raise forms.ValidationError(f"غرفة «{name}» موجودة.")
        return name

    def clean(self):
        data = super().clean()
        if (data.get("x") is None) != (data.get("y") is None):
            data["x"] = data["y"] = None
        return data


class ProgressForm(forms.Form):
    progress = forms.IntegerField(label="نسبة التنفيذ", min_value=0, max_value=100)
    status = forms.ChoiceField(label="الحالة", choices=Project.Status.choices, required=False)
