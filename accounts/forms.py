import re

from django import forms
from django.contrib.auth.forms import AuthenticationForm

from .models import User

USERNAME_RE = re.compile(r"^[a-z0-9._-]{3,40}$")


class LoginForm(AuthenticationForm):
    username = forms.CharField(label="اسم المستخدم", widget=forms.TextInput(attrs={"autocomplete": "username", "dir": "ltr", "autofocus": True, "autocapitalize": "none", "spellcheck": "false"}))
    password = forms.CharField(label="كلمة المرور", strip=False, widget=forms.PasswordInput(attrs={"autocomplete": "current-password", "dir": "ltr"}))
    remember = forms.BooleanField(label="تذكرني على هذا الجهاز", required=False, initial=True)

    error_messages = {
        "invalid_login": "اسم المستخدم أو كلمة المرور غير صحيحة.",
        "inactive": "هذا الحساب موقوف. تواصل مع مهندس المشروع.",
    }

    def clean_username(self):
        return self.cleaned_data["username"].strip().lower()


def clean_new_username(value, exclude_pk=None):
    value = (value or "").strip().lower()
    if not USERNAME_RE.match(value):
        raise forms.ValidationError("اسم المستخدم من 3 إلى 40 حرفًا إنجليزيًا صغيرًا أو أرقامًا أو . _ -")
    qs = User.objects.filter(username__iexact=value)
    if exclude_pk:
        qs = qs.exclude(pk=exclude_pk)
    if qs.exists():
        from .utils import suggest_username

        raise forms.ValidationError(f"اسم المستخدم مستخدم بالفعل. جرّب {suggest_username(value)}.")
    return value


class ClientForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["full_name", "username", "phone", "email", "notes", "is_active"]
        labels = {"email": "البريد الإلكتروني", "is_active": "الحساب مفعّل (يستطيع العميل الدخول)", "username": "اسم المستخدم"}
        widgets = {
            "username": forms.TextInput(attrs={"dir": "ltr", "autocapitalize": "none", "spellcheck": "false"}),
            "phone": forms.TextInput(attrs={"dir": "ltr", "inputmode": "tel"}),
            "email": forms.EmailInput(attrs={"dir": "ltr"}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].help_text = ""
        self.fields["full_name"].required = True

    def clean_username(self):
        return clean_new_username(self.cleaned_data["username"], self.instance.pk)


class NewClientForm(ClientForm):
    class Meta(ClientForm.Meta):
        fields = ["full_name", "username", "phone", "email", "notes"]
