"""Rooms of the apartment: the engineer arranges the photos, the client sees only what is shared."""
import json
import re

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.urls import reverse

from .models import ProjectImage, Room
from .tests_base import DecorTestCase, png


class RoomTests(DecorTestCase):
    def setUp(self):
        super().setUp()
        self.room = Room.objects.create(project=self.project_a, name="المعيشة", x=30, y=40)
        self.other = Room.objects.create(project=self.project_b, name="المطبخ")

    def photo(self, room=None, project=None, **kw):
        return ProjectImage.objects.create(project=project or self.project_a, room=room, image=png(), **kw)

    def tour(self):
        self.login(self.client_a)
        html = self.client.get(reverse("portal_home")).content.decode()
        m = re.search(r'<script id="tour-data" type="application/json">(.*?)</script>', html, re.S)
        return html, json.loads(m.group(1)) if m else {}

    def test_engineer_adds_a_room_once(self):
        self.login(self.engineer)
        url = reverse("room_add", args=[self.project_a.pk])
        self.client.post(url, {"name": "المطبخ"})
        self.assertTrue(self.project_a.rooms.filter(name="المطبخ").exists())
        r = self.client.post(url, {"name": "  المطبخ "}, follow=True)
        self.assertContains(r, "موجودة")
        self.assertEqual(self.project_a.rooms.filter(name="المطبخ").count(), 1)
        self.client.post(url, {"name": " "})
        self.assertEqual(self.project_a.rooms.count(), 2)

    def test_place_on_the_model(self):
        self.login(self.engineer)
        url = reverse("room_edit", args=[self.room.pk])
        for x, y, expected in (("12.5", "60", (12.5, 60)), ("150", "10", (12.5, 60)), ("5", "", (None, None)), ("", "", (None, None))):
            self.client.post(url, {"name": "المعيشة", "x": x, "y": y})
            self.room.refresh_from_db()
            self.assertEqual((self.room.x, self.room.y), expected)

    def test_upload_many_into_a_room(self):
        self.login(self.engineer)
        url = reverse("image_upload", args=[self.project_a.pk])
        self.client.post(url, {"images": [png("a.png"), png("b.png")], "room": self.room.pk, "kind": "before", "shared_with_client": "on", "back": "rooms"})
        self.assertEqual(list(self.room.images.values_list("kind", flat=True)), ["before", "before"])
        self.client.post(url, {"images": [png("c.png")], "room": self.other.pk})  # a room of another project
        self.assertEqual(self.project_a.images.count(), 2)
        self.assertEqual(self.other.images.count(), 0)

    def test_photo_cannot_move_to_another_projects_room(self):
        im = self.photo(self.room)
        self.login(self.engineer)
        self.client.post(reverse("image_edit", args=[im.pk]), {"room": self.other.pk, "kind": "", "caption": ""})
        im.refresh_from_db()
        self.assertEqual(im.room, self.room)

    def test_cover_and_order(self):
        a, b, c = (self.photo(self.room, order=i) for i in range(3))
        self.login(self.engineer)
        for im, to, expected in ((c, "first", [c, a, b]), (a, "down", [c, b, a]), (b, "up", [b, c, a]), (b, "up", [b, c, a]), (a, "x", [b, c, a])):
            self.client.post(reverse("image_move", args=[im.pk]), {"to": to})
            self.assertEqual(list(self.room.images.all()), expected)

    def test_deleting_a_room_keeps_its_photos(self):
        im = self.photo(self.room)
        self.login(self.engineer)
        self.client.post(reverse("room_delete", args=[self.room.pk]))
        im.refresh_from_db()
        self.assertIsNone(im.room)
        self.assertTrue(im.image.storage.exists(im.image.name))

    def test_client_sees_the_shared_photos_in_order(self):
        second = self.photo(self.room, order=2, kind="after")
        first = self.photo(self.room, order=1, kind="before")
        hidden = self.photo(self.room, order=0, shared_with_client=False)
        html, tour = self.tour()
        self.assertEqual([p["url"] for p in tour[str(self.room.pk)]], [first.image.url, second.image.url])
        self.assertEqual(tour[str(self.room.pk)][0]["kind"], "قبل البدء")
        self.assertNotIn(hidden.image.url, html)
        self.assertEqual(self.client.get(first.image.url).status_code, 200)
        self.assertIn(self.client.get(hidden.image.url).status_code, (403, 404))

    def test_room_with_only_hidden_photos_is_not_mentioned(self):
        secret = Room.objects.create(project=self.project_a, name="غرفة سرية", x=1, y=1)
        self.photo(secret, shared_with_client=False)
        self.photo(self.room)
        self.assertNotIn("غرفة سرية", self.tour()[0])

    def test_client_never_gets_another_clients_photos(self):
        theirs = self.photo(self.other, project=self.project_b)
        self.photo(self.room)
        html, tour = self.tour()
        self.assertEqual(list(tour), [str(self.room.pk)])
        self.assertNotIn(theirs.image.url, html)
        self.assertIn(self.client.get(theirs.image.url).status_code, (403, 404))

    def test_photos_without_a_room_still_show(self):
        loose = self.photo()
        self.assertIn(loose.image.url, self.tour()[0])
        self.photo(self.room)
        self.assertIn(loose.image.url, self.tour()[0])

    def test_client_cannot_open_or_change_anything(self):
        im = self.photo(self.room)
        self.login(self.client_a)
        self.assertNotEqual(self.client.get(reverse("project_rooms", args=[self.project_a.pk])).status_code, 200)
        for name, pk in (("room_add", self.project_a.pk), ("room_edit", self.room.pk), ("room_delete", self.room.pk),
                         ("image_upload", self.project_a.pk), ("image_edit", im.pk), ("image_move", im.pk), ("image_delete", im.pk)):
            self.client.post(reverse(name, args=[pk]), {"name": "x", "to": "first", "images": [png()]})
        self.room.refresh_from_db()
        self.assertEqual((self.room.name, self.project_a.rooms.count(), self.project_a.images.count()), ("المعيشة", 1, 1))

    def test_pages_open(self):
        self.photo(self.room)
        self.photo()
        self.login(self.engineer)
        r = self.client.get(reverse("project_rooms", args=[self.project_a.pk]) + "?open=x")
        self.assertContains(r, "صور من غير غرفة")
        self.assertContains(self.client.get(reverse("project_edit", args=[self.project_a.pk])), reverse("project_rooms", args=[self.project_a.pk]))
        self.assertContains(self.client.get(f"/projects/{self.project_a.pk}/?tab=images"), "المعيشة")


class RoomMigrationTests(TransactionTestCase):
    def test_labels_become_rooms_and_no_photo_is_lost(self):
        executor = MigrationExecutor(connection)
        latest = executor.loader.graph.leaf_nodes()
        try:
            executor.migrate([("projects", "0003_optional_contract_value"), ("finance", None)])
            old = executor.loader.project_state([("projects", "0003_optional_contract_value")]).apps
            user = old.get_model("accounts", "User").objects.create(username="c")
            Project, Image = old.get_model("projects", "Project"), old.get_model("projects", "ProjectImage")
            p = Project.objects.create(name="p", client=user, area=100, start_date="2026-01-01")
            for caption, x, y in (("المعيشة", 0, 47.3), ("المعيشة", 5, 5), ("", 9, 9), ("من غير مكان", None, None)):
                Image.objects.create(project=p, caption=caption, image="x.png", hotspot_x=x, hotspot_y=y)
            executor = MigrationExecutor(connection)
            executor.migrate(latest)
            self.assertEqual(ProjectImage.objects.count(), 4)
            living = Room.objects.get(name="المعيشة")
            self.assertEqual((living.x, living.y, living.images.count()), (0, 47.3, 2))
            self.assertEqual(Room.objects.count(), 2)
            self.assertEqual(ProjectImage.objects.filter(room=None).count(), 1)
        finally:
            MigrationExecutor(connection).migrate(latest)
