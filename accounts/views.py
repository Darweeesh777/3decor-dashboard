from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.db import transaction
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from finance.services import ZERO, project_summary

from .decorators import engineer_required
from .forms import ClientForm, LoginForm, NewClientForm
from .models import User
from .utils import generate_password, suggest_username

CREDENTIALS_KEY = "new_credentials"


def remember_credentials(request, user, password, reason):
    """Keep the one-time password in the session so it is shown once, then forgotten."""
    request.session[CREDENTIALS_KEY] = {"user": user.pk, "name": user.display_name, "username": user.username, "password": password, "reason": reason}


def pop_credentials(request):
    return request.session.pop(CREDENTIALS_KEY, None)


def home(request):
    if not request.user.is_authenticated:
        return redirect("login")
    return redirect("dashboard" if request.user.is_engineer else "portal_home")


def login_view(request):
    if request.user.is_authenticated:
        return redirect("home")
    form = LoginForm(request, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.get_user()
        drop_pending_messages(request)
        login(request, user)
        if not form.cleaned_data.get("remember"):
            request.session.set_expiry(0)
        nxt = request.POST.get("next") or request.GET.get("next")
        if nxt and url_has_allowed_host_and_scheme(nxt, {request.get_host()}, require_https=request.is_secure()):
            return redirect(nxt)
        return redirect("home")
    return render(request, "auth/login.html", {"form": form, "next": request.GET.get("next", "")})


def drop_pending_messages(request):
    """A notice meant for one person ("مصروف 777 ج.م") must not greet the next one on the same browser."""
    list(messages.get_messages(request))


@require_POST
def logout_view(request):
    drop_pending_messages(request)
    logout(request)
    messages.info(request, "تم تسجيل الخروج.")
    return redirect("login")


@login_required
def password_change(request):
    form = PasswordChangeForm(request.user, request.POST or None)
    form.fields["old_password"].label = "كلمة المرور الحالية"
    form.fields["new_password1"].label = "كلمة المرور الجديدة"
    form.fields["new_password1"].help_text = "8 أحرف على الأقل، وتجنّب الكلمات الشائعة."
    form.fields["new_password2"].label = "تأكيد كلمة المرور الجديدة"
    if request.method == "POST" and form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)
        messages.success(request, "تم تغيير كلمة المرور.")
        return redirect("home")
    return render(request, "auth/password_change.html", {"form": form})


@engineer_required
def clients(request):
    q = request.GET.get("q", "").strip()
    qs = User.objects.filter(role=User.Role.CLIENT).annotate(n_projects=Count("projects"))
    if q:
        qs = qs.filter(Q(full_name__icontains=q) | Q(username__icontains=q) | Q(phone__icontains=q))
    return render(request, "accounts/clients.html", {"clients": qs, "q": q, "credentials": pop_credentials(request)})


@engineer_required
def client_new(request):
    form = NewClientForm(request.POST or None, initial={"username": ""})
    if request.method == "POST" and form.is_valid():
        password = generate_password()
        with transaction.atomic():
            user = form.save(commit=False)
            user.role = User.Role.CLIENT
            user.set_password(password)
            user.save()
        remember_credentials(request, user, password, "created")
        messages.success(request, f"تم إنشاء حساب {user.display_name}.")
        return redirect("client_detail", user.pk)
    return render(request, "accounts/client_form.html", {"form": form, "is_new": True})


@engineer_required
def client_detail(request, pk):
    client = get_object_or_404(User, pk=pk, role=User.Role.CLIENT)
    projects = list(client.projects.all())
    rows = [{"project": p, "summary": project_summary(p)} for p in projects]
    from finance.models import Payment

    payments = Payment.objects.filter(project__client=client).select_related("project")
    # What is left is worked out only over projects with a contract value.
    agreed = [r["summary"] for r in rows if r["summary"]["contract"]]
    totals = {
        "contract": sum((s["contract"] for s in agreed), ZERO) if agreed or not rows else None,
        "collected": sum((r["summary"]["collected"] for r in rows), ZERO),
    }
    totals["remaining"] = None if totals["contract"] is None else max(totals["contract"] - sum((s["collected"] for s in agreed), ZERO), ZERO)
    creds = pop_credentials(request)
    if creds and creds.get("user") != client.pk:
        creds = None
    return render(request, "accounts/client_detail.html", {"client": client, "rows": rows, "payments": payments, "totals": totals, "credentials": creds})


@engineer_required
def client_edit(request, pk):
    client = get_object_or_404(User, pk=pk, role=User.Role.CLIENT)
    form = ClientForm(request.POST or None, instance=client)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "تم حفظ بيانات العميل.")
        return redirect("client_detail", client.pk)
    return render(request, "accounts/client_form.html", {"form": form, "client": client})


@engineer_required
@require_POST
def client_reset_password(request, pk):
    client = get_object_or_404(User, pk=pk, role=User.Role.CLIENT)
    password = generate_password()
    client.set_password(password)
    client.save(update_fields=["password"])
    remember_credentials(request, client, password, "reset")
    messages.success(request, "تم إنشاء كلمة مرور جديدة. كلمة المرور القديمة لم تعد تعمل.")
    nxt = request.POST.get("next")
    if nxt and url_has_allowed_host_and_scheme(nxt, {request.get_host()}):
        return redirect(nxt)
    return redirect("client_detail", client.pk)


@engineer_required
def suggest_username_view(request):
    name = request.GET.get("name", "")
    return JsonResponse({"username": suggest_username(name) if name.strip() else ""})


def error_403(request, exception=None):
    return render(request, "errors/403.html", status=403)


def error_404(request, exception=None):
    return render(request, "errors/404.html", status=404)
