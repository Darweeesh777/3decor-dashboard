from django import forms
from django.utils import timezone

from accounts.models import User
from projects.fields import DateInput, MoneyField
from projects.models import Project, Stage

from .models import CompanySettings, Expense, ExpenseItem, ItemPhrase, Payment, validate_receipt
from .parsing.text import keyword_key
from .services import similar_expenses

RECEIPT_ACCEPT = "image/jpeg,image/png,image/webp,application/pdf"


class SimilarExpenseMixin:
    """Warns once about an expense with the same project, amount and date, then lets the engineer go on.

    The page sends back, in `similar_ok`, the ids it has already shown. Anything not shown yet stops the save.
    """

    similar = ()

    def look_for_similar(self, project, amount, date, exclude=None):
        self.similar = similar_expenses(project, amount, date, exclude) if project and amount and date else []
        return self.similar

    def not_shown_yet(self):
        shown = (self.data.get(self.add_prefix("similar_ok")) or "").split(",")
        return any(str(e.pk) not in shown for e in self.similar)

    @property
    def similar_ids(self):
        return ",".join(str(e.pk) for e in self.similar)


class TransactionForm(forms.ModelForm):
    amount = MoneyField(label="المبلغ بالجنيه", widget=forms.TextInput(attrs={"inputmode": "decimal", "dir": "ltr", "class": "money am", "autocomplete": "off", "placeholder": "0"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["project"].queryset = Project.objects.select_related("client").order_by("name")
        self.fields["project"].empty_label = "اختر المشروع"
        if not self.instance.pk:
            self.fields["date"].initial = timezone.localdate()

    class Meta:
        fields = ["amount", "project", "date", "method", "description", "notes", "receipt"]
        widgets = {
            "date": DateInput(),
            "description": forms.TextInput(attrs={"placeholder": "مثال: الدفعة الثالثة"}),
            "notes": forms.Textarea(attrs={"rows": 2, "placeholder": "اختياري"}),
            "receipt": forms.ClearableFileInput(attrs={"accept": RECEIPT_ACCEPT}),
        }


class PaymentForm(TransactionForm):
    class Meta(TransactionForm.Meta):
        model = Payment
        fields = ["amount", "project", "payment_type", "date", "method", "description", "notes", "receipt"]


class ExpenseForm(SimilarExpenseMixin, TransactionForm):
    class Meta(TransactionForm.Meta):
        model = Expense
        fields = ["amount", "project", "item", "category", "stage", "date", "method", "description", "notes", "receipt"]
        widgets = {**TransactionForm.Meta.widgets, "description": forms.TextInput(attrs={"placeholder": "مثال: خامات دهان"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["item"].empty_label = "اختر البند"
        self.fields["item"].required = not self.instance.pk or bool(self.instance.item_id)  # old expenses may stay without one
        self.fields["item"].error_messages["required"] = "اختر البند."
        self.fields["stage"].queryset = Stage.objects.select_related("project")
        self.fields["stage"].empty_label = "بدون مرحلة"
        self.fields["stage"].label_from_instance = lambda s: f"{s.project.name} — {s.name}"

    def clean(self):
        data = super().clean()
        stage, project = data.get("stage"), data.get("project")
        if stage and project and stage.project_id != project.pk:
            self.add_error("stage", "المرحلة لا تتبع هذا المشروع.")
        if not self.instance.pk or {"project", "amount", "date"} & set(self.changed_data):
            self.look_for_similar(project, data.get("amount"), data.get("date"), self.instance.pk)
            if self.not_shown_yet():
                self.add_error(None, "فيه مصروف شبهه متسجل قبل كده.")
        return data


class ReceiptForm(forms.Form):
    receipt = forms.FileField(validators=[validate_receipt], error_messages={"required": "اختار صورة الإيصال."})


class SimilarForm(forms.Form):
    project = forms.ModelChoiceField(queryset=Project.objects.all())
    amount = MoneyField()
    date = forms.DateField()
    exclude = forms.IntegerField(required=False)


class NoReceiptFilterForm(forms.Form):
    project = forms.ModelChoiceField(label="المشروع", queryset=Project.objects.order_by("name"), required=False, empty_label="كل المشروعات")


class SettingsForm(forms.ModelForm):
    opening_balance = MoneyField(label="الرصيد الافتتاحي للشركة", min_value=None, required=False)

    class Meta:
        model = CompanySettings
        fields = ["opening_balance"]

    def clean_opening_balance(self):
        return self.cleaned_data.get("opening_balance") or 0


CATEGORY_CHOICES = [("", "كل التصنيفات")] + \
    [(f"in:{v}", f"دفعة: {l}") for v, l in Payment.Type.choices] + \
    [(f"out:{v}", f"مصروف: {l}") for v, l in Expense.Category.choices]


def item_choices():
    return [("", "كل البنود"), ("none", "بدون بند")] + [(str(i.pk), i.name) for i in ExpenseItem.objects.all()]


class TransactionFilterForm(forms.Form):
    project = forms.ModelChoiceField(label="المشروع", queryset=Project.objects.order_by("name"), required=False, empty_label="كل المشروعات")
    kind = forms.ChoiceField(label="النوع", choices=[("", "الكل"), ("in", "الدفعات"), ("out", "المصروفات")], required=False)
    item = forms.ChoiceField(label="البند", choices=item_choices, required=False)
    category = forms.ChoiceField(label="التصنيف", choices=CATEGORY_CHOICES, required=False)
    date_from = forms.DateField(label="من", required=False, widget=DateInput())
    date_to = forms.DateField(label="إلى", required=False, widget=DateInput())
    q = forms.CharField(label="بحث", required=False, widget=forms.TextInput(attrs={"placeholder": "البيان أو الملاحظات"}))


class ActivityFilterForm(forms.Form):
    project = forms.ModelChoiceField(label="المشروع", queryset=Project.objects.order_by("name"), required=False, empty_label="كل المشروعات")
    user = forms.ModelChoiceField(label="المستخدم", queryset=User.objects.filter(role=User.Role.ENGINEER), required=False, empty_label="كل المستخدمين")
    date_from = forms.DateField(label="من", required=False, widget=DateInput())
    date_to = forms.DateField(label="إلى", required=False, widget=DateInput())


class KeywordForm(forms.Form):
    word = forms.CharField(label="الكلمة", max_length=40, widget=forms.TextInput(attrs={"placeholder": "مثال: سباك", "autocomplete": "off"}))
    item = forms.ModelChoiceField(label="البند", queryset=ExpenseItem.objects.all(), required=False, empty_label="أي بند")
    category = forms.ChoiceField(label="النوع", choices=[("", "حسب الكلام")] + Expense.Category.choices, required=False)

    def clean_word(self):
        word = " ".join(self.cleaned_data["word"].split())
        self.key = keyword_key(word)
        if len(self.key) < 2 or not all(part.isalpha() for part in self.key.split()):
            raise forms.ValidationError("اكتب كلمة من حروف بس.")
        return word

    def clean(self):
        data = super().clean()
        if not self.errors and not data.get("item") and not data.get("category"):
            raise forms.ValidationError("اختار البند أو النوع.")
        return data


class ItemForm(forms.ModelForm):
    class Meta:
        model = ExpenseItem
        fields = ["name"]


class PhraseForm(forms.ModelForm):
    class Meta:
        model = ItemPhrase
        fields = ["item", "text"]
