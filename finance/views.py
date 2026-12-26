from itertools import chain

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q, Sum
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST, require_safe

from accounts.decorators import engineer_required
from projects.formatting import format_amount
from projects.models import Project

from .activity import create_transaction, delete_transaction, update_transaction
from .forms import (ActivityFilterForm, ExpenseForm, NoReceiptFilterForm, PaymentForm, ReceiptForm, SettingsForm, SimilarForm,
                    TransactionFilterForm)
from .models import ActivityLog, CompanySettings, Expense, Payment
from .services import ZERO, company_summary, similar_expenses, without_receipt

KINDS = {
    "payment": {"model": Payment, "form": PaymentForm, "prefix": "pay", "title_new": "سجّل دفعة", "title": "دفعة واردة"},
    "expense": {"model": Expense, "form": ExpenseForm, "prefix": "exp", "title_new": "سجّل مصروفًا", "title": "مصروف"},
}


def _cfg(kind):
    if kind not in KINDS:
        raise Http404
    return KINDS[kind]


def _next(request, fallback):
    nxt = request.POST.get("next") or request.GET.get("next")
    if nxt and url_has_allowed_host_and_scheme(nxt, {request.get_host()}, require_https=request.is_secure()):
        return nxt
    return fallback


@engineer_required
def transactions(request):
    f = TransactionFilterForm(request.GET or None)
    pays = Payment.objects.select_related("project", "project__client")
    exps = Expense.objects.select_related("project", "item", "stage")
    kind = ""
    if f.is_valid():
        d = f.cleaned_data
        kind = d.get("kind") or ""
        if d.get("project"):
            pays, exps = pays.filter(project=d["project"]), exps.filter(project=d["project"])
        if d.get("date_from"):
            pays, exps = pays.filter(date__gte=d["date_from"]), exps.filter(date__gte=d["date_from"])
        if d.get("date_to"):
            pays, exps = pays.filter(date__lte=d["date_to"]), exps.filter(date__lte=d["date_to"])
        if d.get("q"):
            cond = Q(description__icontains=d["q"]) | Q(notes__icontains=d["q"])
            pays, exps = pays.filter(cond), exps.filter(cond)
        if d.get("item"):
            pays = pays.none()
            exps = exps.filter(item=None) if d["item"] == "none" else exps.filter(item=d["item"])
        cat = d.get("category") or ""
        if cat.startswith("in:"):
            kind = "in"
            pays = pays.filter(payment_type=cat[3:])
            exps = exps.none()
        elif cat.startswith("out:"):
            kind = "out"
            pays = pays.none()
            exps = exps.filter(category=cat[4:])
    if kind == "in":
        exps = exps.none()
    elif kind == "out":
        pays = pays.none()
    total_in = pays.aggregate(t=Sum("amount"))["t"] or ZERO
    total_out = exps.aggregate(t=Sum("amount"))["t"] or ZERO
    rows = sorted(chain(pays, exps), key=lambda t: (t.date, t.created_at), reverse=True)
    page = Paginator(rows, 30).get_page(request.GET.get("page"))
    return render(request, "finance/transactions.html", {
        "filter": f, "page": page, "total_in": total_in, "total_out": total_out, "net": total_in - total_out,
        "count": len(rows), "summary": company_summary(), "no_receipt": without_receipt().count(), "filtered": bool(request.GET.dict().keys() - {"page"}),
    })


@engineer_required
def txn_new(request, kind):
    cfg = _cfg(kind)
    initial = {}
    if request.GET.get("project", "").isdigit():
        initial["project"] = request.GET["project"]
    form = cfg["form"](request.POST or None, request.FILES or None, prefix=cfg["prefix"], initial=initial)
    if request.method == "POST" and form.is_valid():
        obj = create_transaction(form.save(commit=False), request.user)
        verb = "الدفعة" if kind == "payment" else "المصروف"
        messages.success(request, f"تم تسجيل {verb} بقيمة {format_amount(obj.amount)} ج.م على {obj.project.name}.")
        return redirect(_next(request, obj.project.get_absolute_url()))
    return render(request, "finance/txn_form.html", {"form": form, "kind": kind, "title": cfg["title_new"], "next": _next(request, "")})


@engineer_required
def txn_detail(request, kind, pk):
    cfg = _cfg(kind)
    obj = get_object_or_404(cfg["model"].objects.select_related("project", "project__client", "created_by"), pk=pk)
    return render(request, "finance/txn_detail.html", {"t": obj, "kind": kind, "title": cfg["title"]})


@engineer_required
def txn_edit(request, kind, pk):
    cfg = _cfg(kind)
    obj = get_object_or_404(cfg["model"], pk=pk)
    form = cfg["form"](request.POST or None, request.FILES or None, instance=obj, prefix=cfg["prefix"])
    if request.method == "POST" and form.is_valid():
        update_transaction(form.save(commit=False), request.user)
        messages.success(request, "تم حفظ التعديل.")
        return redirect("txn_detail", kind=kind, pk=obj.pk)
    return render(request, "finance/txn_form.html", {"form": form, "kind": kind, "title": f"تعديل {cfg['title']}", "obj": obj})


@engineer_required
@require_POST
def txn_receipt(request, kind, pk):
    """Attach a photo to a saved transaction in one step, or replace the one it has."""
    obj = get_object_or_404(_cfg(kind)["model"], pk=pk)
    form = ReceiptForm(request.POST, request.FILES)
    if form.is_valid():
        obj.receipt = form.cleaned_data["receipt"]
        update_transaction(obj, request.user)
        messages.success(request, f"تم حفظ إيصال «{obj.label}» بقيمة {format_amount(obj.amount)} ج.م.")
    else:
        messages.error(request, form.errors["receipt"][0])
    return redirect(_next(request, reverse("txn_detail", args=[kind, pk])))


@engineer_required
@require_safe
def no_receipt(request):
    """Expenses with no receipt photo, newest first, each with a button to take one."""
    f = NoReceiptFilterForm(request.GET or None)
    rows = without_receipt().select_related("project", "item")
    if f.is_bound:
        rows = rows.filter(project=f.cleaned_data["project"]) if f.is_valid() and f.cleaned_data["project"] else rows if f.is_valid() else rows.none()
    page = Paginator(rows, 30).get_page(request.GET.get("page"))
    return render(request, "finance/no_receipt.html", {"filter": f, "page": page, "count": page.paginator.count,
                                                       "total": rows.aggregate(t=Sum("amount"))["t"] or ZERO})


@engineer_required
@require_safe
def similar(request):
    """The warning about a possible repeat, for the page to show before saving. Empty when there is none."""
    f = SimilarForm(request.GET)
    d = f.cleaned_data if f.is_valid() else None
    rows = similar_expenses(d["project"], d["amount"], d["date"], d["exclude"]) if d else []
    return render(request, "finance/_similar.html", {"similar": rows})


@engineer_required
@require_POST
def txn_delete(request, kind, pk):
    cfg = _cfg(kind)
    obj = get_object_or_404(cfg["model"], pk=pk)
    project = obj.project
    delete_transaction(obj, request.user)
    messages.success(request, "تم حذف الحركة وتحديث الأرصدة.")
    return redirect(_next(request, project.get_absolute_url() + "?tab=transactions"))


@engineer_required
@require_safe
def activity_log(request):
    """Read-only history of every change to payments and expenses."""
    f = ActivityFilterForm(request.GET or None)
    logs = ActivityLog.objects.all()
    if f.is_bound:
        if f.is_valid():
            d = f.cleaned_data
            if d["project"]:
                logs = logs.filter(Q(project=d["project"]) | Q(previous_project=d["project"]))
            if d["user"]:
                logs = logs.filter(user=d["user"])
            if d["date_from"]:
                logs = logs.filter(created_at__date__gte=d["date_from"])
            if d["date_to"]:
                logs = logs.filter(created_at__date__lte=d["date_to"])
        else:
            logs = logs.none()
    page = Paginator(logs, 30).get_page(request.GET.get("page"))
    entries = list(page.object_list)
    alive = {(kind, pk) for kind, cfg in KINDS.items()
             for pk in cfg["model"].objects.filter(pk__in=[e.object_id for e in entries if e.kind == kind]).values_list("pk", flat=True)}
    for e in entries:
        e.exists = (e.kind, e.object_id) in alive
    return render(request, "finance/activity.html", {
        "filter": f, "page": page, "entries": entries, "count": page.paginator.count,
        "filtered": bool(request.GET.dict().keys() - {"page"}),
    })


@engineer_required
def finance_settings(request):
    obj = CompanySettings.load()
    form = SettingsForm(request.POST or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "تم حفظ الرصيد الافتتاحي.")
        return redirect("transactions")
    return render(request, "finance/settings.html", {"form": form, "summary": company_summary()})
