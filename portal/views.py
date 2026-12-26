"""Client portal. Every query here is scoped to request.user. Expenses appear only on the spending page, and only for
projects where the engineer allowed it; net figures and the company's percentage never leave the server."""
from django.http import Http404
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
    in_room = {}
    for im in images:
        in_room.setdefault(im.room_id, []).append(im)
    # Only rooms with something to show; a room whose photos are all hidden is not mentioned at all.
    tour = [{"room": r, "images": in_room[r.pk]} for r in project.rooms.all() if r.pk in in_room]
    return render(request, "portal/home.html", {
        "project": project, "projects": projects,
        "s": services.client_summary(project),
        "schedule": services.installment_schedule(project),
        "next": services.next_installment(project),
        "images": in_room.get(None, []) if tour else images, "tour": tour,
        "tour_data": {t["room"].pk: [{"url": i.image.url, "caption": i.caption, "kind": i.get_kind_display()} for i in t["images"]] for t in tour},
        "house": house_context(project, 0),
        "before": image_url(project, "before_image"),
        "after": image_url(project, "cover_image"),
        "stages": [{"name": st.name, "status": st.status} for st in project.stages.all()],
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


@client_required
def spending(request):
    project, projects = _client_project(request)
    if project is None:
        return render(request, "portal/empty.html")
    if not project.show_spending:
        raise Http404
    return render(request, "portal/spending.html", {
        "project": project, "projects": [p for p in projects if p.show_spending],
        "spending": services.client_spending(project),
    })
