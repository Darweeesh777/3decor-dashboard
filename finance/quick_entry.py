"""Quick entry: text → editable drafts → confirmed records. Reads the text; saves only in `save_drafts`."""
import uuid

from django import forms
from django.db import IntegrityError, transaction
from django.utils import timezone

from projects.fields import DateInput, MoneyField
from projects.formatting import format_amount
from projects.models import Project

from .activity import create_transaction
from .forms import RECEIPT_ACCEPT, SimilarExpenseMixin
from .models import ActivityLog, CategoryKeyword, Expense, ExpenseItem, Method, Payment, QuickEntrySubmission, validate_receipt
from .parsing import ParseContext, ProjectName, get_parser
from .parsing.base import NOT_MENTIONED
from .parsing.receipt import UNCLEAR, read_receipt

MAX_TEXT = 2000
MAX_DRAFTS = 20
BLANK = [("", "اختار")]


class QuickTextForm(forms.Form):
    text = forms.CharField(
        label="اكتب أو قول المصروف", max_length=MAX_TEXT,
        widget=forms.Textarea(attrs={"rows": 3, "placeholder": "مثال: صرفت 3500 جنيه أسمنت ورمل لشقة التجمع و1200 للسباك"}),
        error_messages={"required": "اكتب أو قول المصروف الأول.", "max_length": f"النص طويل. الحد الأقصى {MAX_TEXT} حرف."},
    )


class DraftForm(SimilarExpenseMixin, forms.Form):
    """One draft card. The same fields and limits as the ordinary payment and expense forms."""

    skip = forms.BooleanField(label="ماتسجلش دي", required=False)
    kind = forms.ChoiceField(label="الحركة", choices=BLANK + ActivityLog.Kind.choices[::-1], error_messages={"required": "حدد: مصروف ولا دفعة؟"})
    amount = MoneyField(label="المبلغ بالجنيه", error_messages={
        "required": "اكتب المبلغ.", "invalid": "أدخل مبلغًا صحيحًا بالأرقام.", "min_value": "المبلغ يجب أن يكون أكبر من صفر."})
    project = forms.ModelChoiceField(label="المشروع", queryset=Project.objects.none(), empty_label="اختار المشروع", error_messages={"required": "اختار المشروع."})
    item = forms.ModelChoiceField(label="البند", queryset=ExpenseItem.objects.all(), required=False, empty_label="اختار البند")
    category = forms.ChoiceField(label="النوع", choices=BLANK + Expense.Category.choices, required=False)
    payment_type = forms.ChoiceField(label="نوع الدفعة", choices=BLANK + Payment.Type.choices, required=False)
    date = forms.DateField(label="التاريخ", widget=DateInput(), error_messages={"required": "اختار التاريخ."})
    method = forms.ChoiceField(label="طريقة الدفع", choices=BLANK + Method.choices, error_messages={"required": "اختار طريقة الدفع."})
    description = forms.CharField(label="البيان", required=False, max_length=200)
    receipt = forms.FileField(label="الإيصال", required=False, validators=[validate_receipt],
                              widget=forms.FileInput(attrs={"accept": RECEIPT_ACCEPT}))
    options = forms.CharField(required=False, widget=forms.HiddenInput())  # the projects the engineer has to choose from

    def __init__(self, *args, issues=None, **kwargs):
        super().__init__(*args, use_required_attribute=False, **kwargs)
        self.issues = issues or {}
        self.fields["project"].queryset = Project.objects.select_related("client").order_by("name")
        if not self.is_bound and self.initial.get("kind") == "expense":
            self.look_for_similar(*(self.initial.get(k) for k in ("project", "amount", "date")))

    def clean(self):
        data = super().clean()
        if data.get("skip"):
            self._errors.clear()  # a skipped card may stay incomplete
            return data
        if data.get("kind") == "expense":
            for name, message in (("item", "اختار البند."), ("category", "اختار النوع.")):
                if not data.get(name) and name not in self.errors:
                    self.add_error(name, message)
            self.look_for_similar(data.get("project"), data.get("amount"), data.get("date"))
            if self.not_shown_yet():
                self.add_error(None, "فيه مصروف شبهه متسجل قبل كده.")
        if data.get("kind") == "payment" and not data.get("payment_type"):
            self.add_error("payment_type", "اختار نوع الدفعة.")
        return data

    def cells(self):
        """(field, note) for the card; a note means the field is highlighted."""
        for name in ("kind", "amount", "project", "item", "category", "payment_type", "date", "method", "description"):
            note = " ".join(self.errors.get(name, [])) if self.is_bound else self.issues.get(name, "")
            yield self[name], note

    def project_choices(self):
        raw = self["options"].value() or ""
        ids = [int(x) for x in raw.split(",") if x.isdigit()]
        return Project.objects.filter(pk__in=ids).select_related("client").order_by("name") if ids else []

    def build(self, source_text):
        d = self.cleaned_data
        common = {k: d[k] for k in ("amount", "project", "date", "method", "description")} | {"source_text": source_text, "receipt": d["receipt"] or ""}
        if d["kind"] == "payment":
            return Payment(payment_type=d["payment_type"], **common)
        return Expense(item=d["item"], category=d["category"], **common)


def _context():
    words = list(CategoryKeyword.objects.all())
    return ParseContext(
        today=timezone.localdate(),
        projects=[ProjectName(p.pk, p.name, p.client.display_name) for p in Project.objects.select_related("client")],
        keywords={k.key: k.category for k in words if k.category},
        items={k.key: k.item_id for k in words if k.item_id},
    )


def parse_text(text):
    context = _context()
    drafts = get_parser().parse(text, context)
    for d in drafts:  # the owner's choice: what was not mentioned is today, cash and an installment; what was unclear stays empty
        for name, value in (("date", context.today), ("method", Method.CASH.value), ("payment_type", Payment.Type.INSTALLMENT.value)):
            if (name != "payment_type" or d.kind == "payment") and d.issues.get(name) == NOT_MENTIONED[name]:
                setattr(d, name, value)
                del d.issues[name]
    return drafts


def forms_for(drafts):
    out = []
    for i, d in enumerate(drafts):
        initial = {k: getattr(d, k) for k in ("kind", "amount", "project", "item", "category", "payment_type", "date", "method", "description")}
        initial["options"] = ",".join(map(str, d.project_options))
        out.append(DraftForm(initial=initial, issues=d.issues, prefix=f"d{i}"))
    return out


def blank_card():
    """An empty expense card for the receipt photo page."""
    return DraftForm(initial={"kind": "expense"}, issues=UNCLEAR, prefix="d0")


def receipt_fields(texts):
    """What the browser's readings of one photo say: values for the card, and a note for each field to check or fill."""
    d = read_receipt([t[:MAX_TEXT] for t in texts[:3]], _context())
    values = {"amount": format_amount(d.amount) if d.amount else "", "date": d.date.isoformat() if d.date else "", "item": d.item or "",
              "category": d.category, "method": d.method, "description": d.description}
    return {"values": values, "notes": d.issues}


def bound_forms(data, files=None):
    count = data.get("count", "")
    count = int(count) if count.isdigit() else 0
    return [DraftForm(data, files, prefix=f"d{i}") for i in range(min(count, MAX_DRAFTS))]


def new_token():
    return uuid.uuid4()


def save_drafts(forms_, token, text, user):
    """Saves every draft that was not skipped, all or nothing. Returns None if this token was already used."""
    with transaction.atomic():
        try:
            with transaction.atomic():
                QuickEntrySubmission.objects.create(token=token, user=user)
        except IntegrityError:
            return None
        return [create_transaction(f.build(text), user) for f in forms_ if not f.cleaned_data.get("skip")]
