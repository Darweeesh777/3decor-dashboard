"""The engineer's side of the photos: the rooms of an apartment, their place on the model, and the photos in each."""
from django.contrib import messages
from django.db import transaction
from django.db.models import Max
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.decorators import engineer_required

from .forms import ImageEditForm, ImageUploadForm, RoomForm
from .models import Project, ProjectImage, Room
from .views import house_context

ROOM_NAMES = ["المعيشة", "الريسبشن", "السفرة", "المطبخ", "النوم الرئيسية", "نوم الأطفال", "الحمام", "المكتب", "الطرقة", "البلكونة"]


def _rooms_page(project, room=None):
    url = reverse("project_rooms", args=[project.pk])
    return redirect(f"{url}?open={room.pk}#room-{room.pk}" if room else url)


def _back(request, project, room=None):
    """To the page the form was on: the rooms page, or the project's images tab."""
    return _rooms_page(project, room) if request.POST.get("back") == "rooms" else redirect(f"{project.get_absolute_url()}?tab=images")


def _errors(form):
    return " ".join(e for errs in form.errors.values() for e in errs)


@engineer_required
def project_rooms(request, pk):
    project = get_object_or_404(Project, pk=pk)
    rooms = list(project.rooms.prefetch_related("images"))
    opened = request.GET.get("open", "")
    taken = {r.name for r in rooms}
    return render(request, "projects/rooms.html", {
        "project": project, "rooms": rooms, "house": house_context(project, 0), "kinds": ProjectImage.Kind.choices,
        "loose": project.images.filter(room=None), "names": [n for n in ROOM_NAMES if n not in taken],
        "opened": int(opened) if opened.isdigit() else 0,
    })


@engineer_required
@require_POST
def room_add(request, pk):
    project = get_object_or_404(Project, pk=pk)
    form = RoomForm(request.POST, instance=Room(project=project))
    if not form.is_valid():
        messages.error(request, _errors(form))
        return _rooms_page(project)
    form.instance.order = (project.rooms.aggregate(m=Max("order"))["m"] or 0) + 1
    room = form.save()
    messages.success(request, f"تمت إضافة «{room.name}». حدد مكانها على المجسم وارفع صورها.")
    return _rooms_page(project, room)


@engineer_required
@require_POST
def room_edit(request, pk):
    room = get_object_or_404(Room.objects.select_related("project"), pk=pk)
    form = RoomForm(request.POST, instance=room)
    if form.is_valid():
        form.save()
        messages.success(request, f"تم حفظ «{room.name}».")
    else:
        messages.error(request, _errors(form))
    return _rooms_page(room.project, room)


@engineer_required
@require_POST
def room_delete(request, pk):
    """The photos stay in the project, without a room."""
    room = get_object_or_404(Room.objects.select_related("project"), pk=pk)
    room.delete()
    messages.success(request, f"تم حذف «{room.name}». صورها لسه موجودة تحت «صور من غير غرفة».")
    return _rooms_page(room.project)


@engineer_required
@require_POST
def image_upload(request, pk):
    project = get_object_or_404(Project, pk=pk)
    form = ImageUploadForm(request.POST, request.FILES, project=project)
    room = None
    if form.is_valid():
        d = form.cleaned_data
        room = d["room"]
        start = (project.images.aggregate(m=Max("order"))["m"] or 0) + 1
        with transaction.atomic():
            for i, f in enumerate(d["images"]):
                ProjectImage.objects.create(project=project, image=f, caption=d["caption"], room=room, kind=d["kind"],
                                            shared_with_client=d["shared_with_client"], order=start + i)
        n = len(d["images"])
        where = f" في «{room.name}»" if room else ""
        messages.success(request, (f"تم رفع {n} صورة" if n > 1 else "تم رفع الصورة") + where + ".")
    else:
        messages.error(request, _errors(form))
        room = project.rooms.filter(pk=request.POST["room"]).first() if request.POST.get("room", "").isdigit() else None
    return _back(request, project, room)


@engineer_required
@require_POST
def image_edit(request, pk):
    img = get_object_or_404(ProjectImage.objects.select_related("project"), pk=pk)
    form = ImageEditForm(request.POST, instance=img)
    if form.is_valid():
        form.save()
        messages.success(request, "تم حفظ الصورة.")
    else:
        messages.error(request, "تعذّر حفظ الصورة.")
        img.refresh_from_db()
    return _back(request, img.project, img.room)


@engineer_required
@require_POST
def image_move(request, pk):
    """Reorder a photo inside its room: to=first makes it the cover, up and down move it one place."""
    img = get_object_or_404(ProjectImage.objects.select_related("project", "room"), pk=pk)
    with transaction.atomic():
        photos = list(ProjectImage.objects.select_for_update().filter(project=img.project, room=img.room))
        at = photos.index(img)
        to = {"first": 0, "up": max(at - 1, 0), "down": min(at + 1, len(photos) - 1)}.get(request.POST.get("to"), at)
        photos.insert(to, photos.pop(at))
        for order, p in enumerate(photos):
            if p.order != order:
                ProjectImage.objects.filter(pk=p.pk).update(order=order)
    return _back(request, img.project, img.room)


@engineer_required
@require_POST
def image_delete(request, pk):
    img = get_object_or_404(ProjectImage.objects.select_related("project", "room"), pk=pk)
    project, room = img.project, img.room
    img.image.delete(save=False)
    img.delete()
    messages.success(request, "تم حذف الصورة.")
    return _back(request, project, room)
