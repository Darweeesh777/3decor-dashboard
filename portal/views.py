"""Client portal. Every query here is scoped to request.user; expenses and net figures never leave the server."""
from django.shortcuts import get_object_or_404, render

from accounts.decorators import client_required
from finance import services
from projects.models import Project
from projects.views import house_context, image_url


def _client_project(request):
    projects = Project.objects.filter(client=request.user).order_by("-updated_at")
    pid = request.GET.get("p", "")
    if pid.isdigit():
        return get_object_or_404(projects, pk=int(pid)), projects
    return projects.first(), projects


@client_required
def home(request):
    project, projects = _client_project(request)
    if project is None:
        return render(request, "portal/empty.html")
    images = list(project.images.filter(shared_with_client=True))
    tour = [i for i in images if i.has_hotspot]
    stage_rows = project.stage_progress()
    return render(request, "portal/home.html", {
        "project": project, "projects": projects,
        "s": services.client_summary(project),
        "schedule": services.installment_schedule(project),
        "next": services.next_installment(project),
        "images": images, "tour": tour, "first_tour": tour[0] if tour else None,
        "house": house_context(project, 0),
        "before": image_url(project, "before_image"),
        "after": image_url(project, "cover_image"),
        "stages": [{"name": st.name, "done": d} for st, d in stage_rows],
    })


@client_required
def payments(request):
    project, projects = _client_project(request)
    if project is None:
        return render(request, "portal/empty.html")
    return render(request, "portal/payments.html", {
        "project": project, "projects": projects,
        "s": services.client_summary(project),
        "schedule": services.installment_schedule(project),
        "next": services.next_installment(project),
        "payments": project.payments.order_by("-date", "-id"),
    })
