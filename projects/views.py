import json
import mimetypes

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.templatetags.static import static
from django.utils import timezone
from django.utils._os import safe_join
from django.views.decorators.http import require_POST

from accounts.decorators import engineer_required
from accounts.models import User
from accounts.utils import generate_password
from accounts.views import pop_credentials, remember_credentials
from finance import services
from finance.activity import log_stage_removal
from finance.models import Expense, Payment

from .forms import (ImageUploadForm, InstallmentForm, ProgressForm, ProjectCreateForm, ProjectEditForm,
                    StageDatesForm, StageFormSet)
from .models import Installment, Project, ProjectImage, Stage

DEMO_IMAGES = {
    "model_raw": "img/demo/model-raw.webp",
    "model_done": "img/demo/model-done.webp",
    "cover_image": "img/demo/living.webp",
    "before_image": "img/demo/living-raw.webp",
}


def image_url(project, field):
    f = getattr(project, field)
    if f:
        return f.url
    return static(DEMO_IMAGES[field]) if field in ("model_raw", "model_done") else ""


def house_context(project, index=0):
    return {
        "raw": image_url(project, "model_raw"),
        "done": image_url(project, "model_done"),
        "mirror": bool(index % 2) and not project.model_done,  # vary the shared demo model, like the design
        "progress": project.progress,
    }


# ---------------------------------------------------------------- dashboard
@engineer_required
def dashboard(request):
    projects = list(services.with_totals(Project.objects.select_related("client").prefetch_related("stages")).order_by("status", "-updated_at"))
    order = {Project.Status.IN_PROGRESS: 0, Project.Status.NEW: 1, Project.Status.ON_HOLD: 2, Project.Status.COMPLETED: 3}
    projects.sort(key=lambda p: (order.get(p.status, 9), -p.updated_at.timestamp()))
    strip = []
    for i, p in enumerate(projects):
        h = house_context(p, i)
        strip.append({
            "id": p.pk, "name": p.name, "url": p.get_absolute_url(), "progress": p.progress, "stage": p.current_stage,
            "status": p.get_status_display(), "collected": float(p.collected), "spent": float(p.spent),
            "net": float(p.collected - p.spent), "raw": h["raw"], "done": h["done"], "mirror": h["mirror"],
            "thumb": image_url(p, "cover_image") or static("img/demo/living.webp"),
        })
    return render(request, "engineer/dashboard.html", {
        "summary": services.company_summary(),
        "statuses": services.status_counts(),
        "projects": projects,
        "strip": strip,
        "strip_json": json.dumps(strip, ensure_ascii=False),
        "first": projects[0] if projects else None,
        "first_house": house_context(projects[0], 0) if projects else None,
        "months": services.monthly_flow(),
        "due": services.due_installments(),
        "recent": services.recent_transactions(8),
    })


# ---------------------------------------------------------------- projects
@engineer_required
def project_list(request):
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    qs = services.with_totals(Project.objects.select_related("client"))
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(client__full_name__icontains=q) | Q(address__icontains=q) | Q(client__username__icontains=q))
    if status in Project.Status.values:
        qs = qs.filter(status=status)
    counts = services.status_counts()
    return render(request, "projects/list.html", {
        "projects": qs.order_by("-updated_at"), "q": q, "status": status, "counts": counts,
        "total": sum(c["count"] for c in counts.values()),
    })


@engineer_required
def project_new(request):
    form = ProjectCreateForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        password = None
        with transaction.atomic():
            if d["client_mode"] == "existing":
                client = d["existing_client"]
            else:
                password = generate_password()
                client = User(role=User.Role.CLIENT, username=d["client_username"], full_name=d["client_full_name"].strip(), phone=d.get("client_phone", ""))
                client.set_password(password)
                client.save()
            project = form.save(commit=False)
            project.client = client
            project.progress = 100 if project.status == Project.Status.COMPLETED else 0
            project.save()
            project.create_default_stages()
            if project.status == Project.Status.COMPLETED:
                project.stages.update(status=Stage.Status.DONE)
            if d.get("create_schedule"):
                project.create_default_installments()
        if password:
            remember_credentials(request, client, password, "created")
            messages.success(request, f"تم إنشاء المشروع وحساب العميل {client.display_name}.")
        else:
            messages.success(request, f"تم إنشاء المشروع وربطه بحساب {client.display_name}.")
        return redirect(project)
    return render(request, "projects/form.html", {"form": form, "is_new": True})


@engineer_required
def project_detail(request, pk):
    project = get_object_or_404(Project.objects.select_related("client"), pk=pk)
    tab = request.GET.get("tab", "overview")
    if tab not in ("overview", "transactions", "images"):
        tab = "overview"
    stages, unstaged = services.stage_spending(project)
    summary = services.project_summary(project)
    creds = pop_credentials(request)
    if creds and creds.get("user") != project.client_id:
        creds = None
    ctx = {
        "project": project, "tab": tab,
        "s": summary,
        "house": house_context(project, 0),
        "fee": services.company_fee(project, summary),
        "stages": stages, "unstaged": unstaged, "suggested": project.suggested_progress(), "stage_states": Stage.Status.choices, "today": timezone.localdate(),
        "items": services.item_spending(project),
        "schedule": services.installment_schedule(project),
        "images": project.images.select_related("room"), "rooms": project.rooms.all(), "kinds": ProjectImage.Kind.choices,
        "credentials": creds,
        "installment_form": InstallmentForm(),
        "upload_form": ImageUploadForm(project=project),
    }
    if tab == "transactions":
        ctx["payments"] = project.payments.order_by("-date", "-id")
        ctx["expenses"] = project.expenses.select_related("item", "stage").order_by("-date", "-id")
        ctx["rows"] = services.recent_transactions(10_000, project=project)
    return render(request, "projects/detail.html", ctx)


@engineer_required
def project_edit(request, pk):
    project = get_object_or_404(Project, pk=pk)
    form = ProjectEditForm(request.POST or None, request.FILES or None, instance=project)
    stages = StageFormSet(request.POST or None, instance=project, prefix="stages")
    if request.method == "POST" and form.is_valid() and stages.is_valid():
        with transaction.atomic():
            form.save()
            for i, sf in enumerate(stages.forms):
                if sf.cleaned_data and not sf.cleaned_data.get("DELETE"):
                    sf.instance.order = i
            log_stage_removal([sf.instance for sf in stages.deleted_forms if sf.instance.pk], request.user)
            stages.save()
        messages.success(request, "تم حفظ تعديلات المشروع.")
        return redirect(project)
    return render(request, "projects/form.html", {"form": form, "stages": stages, "project": project})


@engineer_required
@require_POST
def project_progress(request, pk):
    project = get_object_or_404(Project, pk=pk)
    form = ProgressForm(request.POST)
    if form.is_valid():
        project.progress = form.cleaned_data["progress"]
        if form.cleaned_data.get("status"):
            project.status = form.cleaned_data["status"]
        if project.progress == 100 and project.status != Project.Status.ON_HOLD:
            project.status = Project.Status.COMPLETED
        elif project.progress > 0 and project.status == Project.Status.NEW:
            project.status = Project.Status.IN_PROGRESS
        project.save(update_fields=["progress", "status", "updated_at"])
        messages.success(request, f"تم تحديث نسبة التنفيذ إلى {project.progress}٪.")
    else:
        messages.error(request, "النسبة يجب أن تكون رقمًا من 0 إلى 100.")
    return redirect(project)


# ---------------------------------------------------------------- stages
def _stage_row(stage):
    return redirect(f"{stage.project.get_absolute_url()}#stage-{stage.pk}")


@engineer_required
@require_POST
def stage_status(request, pk):
    stage = get_object_or_404(Stage.objects.select_related("project"), pk=pk)
    status, project = request.POST.get("status"), stage.project
    if status not in Stage.Status.values:
        messages.error(request, "اختار حالة المرحلة.")
        return _stage_row(stage)
    with transaction.atomic():
        stage.set_status(status, timezone.localdate())
        stage.save()
        if status != Stage.Status.TODO and project.status == Project.Status.NEW:
            project.status = Project.Status.IN_PROGRESS
        project.save(update_fields=["status", "updated_at"])
    messages.success(request, f"{stage.name}: {stage.get_status_display()}.")
    return _stage_row(stage)


@engineer_required
@require_POST
def stage_dates(request, pk):
    stage = get_object_or_404(Stage.objects.select_related("project"), pk=pk)
    form = StageDatesForm(request.POST, instance=stage)
    if form.is_valid():
        form.save()
        messages.success(request, f"تم حفظ تواريخ {stage.name}.")
    else:
        messages.error(request, " ".join(e for errs in form.errors.values() for e in errs))
    return _stage_row(stage)


# ---------------------------------------------------------------- installments
@engineer_required
@require_POST
def installment_add(request, pk):
    project = get_object_or_404(Project, pk=pk)
    form = InstallmentForm(request.POST)
    if form.is_valid():
        inst = form.save(commit=False)
        inst.project = project
        inst.order = project.installments.count()
        inst.save()
        messages.success(request, f"تمت إضافة {inst.label}.")
    else:
        messages.error(request, "راجع مبلغ وتاريخ الدفعة.")
    return redirect(project)


@engineer_required
@require_POST
def installment_edit(request, pk):
    inst = get_object_or_404(Installment, pk=pk)
    form = InstallmentForm(request.POST, instance=inst)
    if form.is_valid():
        form.save()
        messages.success(request, f"تم تعديل {inst.label}.")
    else:
        messages.error(request, "راجع مبلغ وتاريخ الدفعة.")
    return redirect(inst.project)


@engineer_required
@require_POST
def installment_delete(request, pk):
    inst = get_object_or_404(Installment, pk=pk)
    project = inst.project
    inst.delete()
    for i, other in enumerate(project.installments.all()):
        if other.order != i:
            other.order = i
            other.save(update_fields=["order"])
    messages.success(request, "تم حذف الدفعة من الجدول.")
    return redirect(project)


# ---------------------------------------------------------------- files
@login_required
def protected_file(request, path):
    """Uploaded files are private: engineers see everything, clients only what belongs to their project."""
    user = request.user
    if not user.is_engineer:
        own = Q(client=user)
        allowed = (
            Project.objects.filter(own).filter(Q(cover_image=path) | Q(before_image=path) | Q(model_raw=path) | Q(model_done=path)).exists()
            or ProjectImage.objects.filter(image=path, shared_with_client=True, project__client=user).exists()
            or Payment.objects.filter(receipt=path, project__client=user).exists()
        )
        if not allowed:
            raise Http404
    try:
        full = safe_join(str(settings.MEDIA_ROOT), path)
        f = open(full, "rb")
    except (OSError, ValueError, Exception):
        raise Http404
    ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
    resp = FileResponse(f, content_type=ctype)
    resp["Cache-Control"] = "private, max-age=3600"
    resp["X-Content-Type-Options"] = "nosniff"
    return resp
