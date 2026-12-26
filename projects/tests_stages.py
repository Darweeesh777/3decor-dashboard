"""The engineer decides each stage's state; nothing is worked out from progress or spending."""
from datetime import date, timedelta
from decimal import Decimal
from importlib import import_module

from django.apps import apps
from django.urls import reverse
from django.utils import timezone

from .models import Project
from .tests_base import DecorTestCase


class StageStatusTests(DecorTestCase):
    def setUp(self):
        super().setUp()
        self.stages = list(self.project_a.stages.all())
        self.today = timezone.localdate()

    def press(self, stage, status):
        r = self.client.post(reverse("stage_status", args=[stage.pk]), {"status": status})
        stage.refresh_from_db()
        return r

    def test_press_records_state_and_dates(self):
        self.login(self.engineer)
        s = self.stages[1]
        self.press(s, "doing")
        self.assertEqual((s.status, s.started_on, s.finished_on), ("doing", self.today, None))
        s.started_on = self.today - timedelta(days=9)
        s.save()
        self.press(s, "doing")  # pressing the same state changes nothing
        self.press(s, "done")
        self.assertEqual((s.started_on, s.finished_on), (self.today - timedelta(days=9), self.today))
        self.press(s, "doing")
        self.assertEqual((s.started_on, s.finished_on), (self.today - timedelta(days=9), None))
        self.press(s, "todo")
        self.assertEqual((s.status, s.started_on, s.finished_on), ("todo", None, None))
        self.press(s, "done")  # the start was never recorded, so it is not invented
        self.assertEqual((s.started_on, s.finished_on), (None, self.today))
        self.press(s, "bad")
        self.assertEqual(s.status, "done")

    def test_several_stages_at_once(self):
        self.login(self.engineer)
        for s in self.stages[1:4]:
            self.press(s, "doing")
        self.assertEqual(self.project_a.current_stage, "محارة، تأسيس وعزل")
        self.assertEqual(Project.objects.get(pk=self.project_b.pk).current_stage, "")

    def test_progress_and_spending_do_not_move_stages(self):
        self.login(self.engineer)
        self.client.post(reverse("project_progress", args=[self.project_a.pk]), {"progress": 80})
        self.spend(self.project_a, 5000, stage=self.stages[1])
        self.assertEqual(set(self.project_a.stages.values_list("status", flat=True)), {"todo"})

    def test_starting_work_moves_a_new_project(self):
        Project.objects.filter(pk=self.project_a.pk).update(status="new")
        self.login(self.engineer)
        self.press(self.stages[0], "doing")
        self.project_a.refresh_from_db()
        self.assertEqual(self.project_a.status, "in_progress")

    def test_dates_are_checked(self):
        self.login(self.engineer)
        s = self.stages[0]
        self.press(s, "done")
        url, d = reverse("stage_dates", args=[s.pk]), self.today
        self.client.post(url, {"started_on": d - timedelta(5), "finished_on": d - timedelta(1)})
        s.refresh_from_db()
        good = (d - timedelta(5), d - timedelta(1))
        self.assertEqual((s.started_on, s.finished_on), good)
        for start, end in ((d, d - timedelta(1)), (d, d + timedelta(1))):
            self.client.post(url, {"started_on": start, "finished_on": end})
            s.refresh_from_db()
            self.assertEqual((s.started_on, s.finished_on), good)
        self.press(s, "doing")
        self.client.post(url, {"started_on": d, "finished_on": d})
        s.refresh_from_db()
        self.assertIsNone(s.finished_on)

    def test_suggested_progress(self):
        p = self.project_a
        self.assertIsNone(p.suggested_progress())
        p.stages.update(budget=Decimal(100))
        p.stages.filter(order__lt=2).update(status="done")
        p.stages.filter(order=2).update(status="doing")
        for progress, expected in ((10, 25), (25, None), (30, None), (38, None), (60, 25)):
            p.progress = progress
            self.assertEqual(p.suggested_progress(), expected, progress)
        p.stages.update(status="done")
        self.assertEqual(p.suggested_progress(), 100)
        p.stages.filter(order=0).delete()
        p.stages.filter(order=1).update(budget=0, status="todo")  # a stage without a budget still counts
        self.assertLess(p.suggested_progress(), 100)

    def test_client_sees_the_state_and_cannot_change_it(self):
        self.stages[1].status = "doing"
        self.stages[1].started_on = date(2026, 1, 5)
        self.stages[1].save()
        self.login(self.client_a)
        self.assertContains(self.client.get(reverse("portal_home")), "جارية", count=1)
        self.press(self.stages[1], "done")
        self.client.post(reverse("stage_dates", args=[self.stages[1].pk]), {"started_on": ""})
        self.stages[1].refresh_from_db()
        self.assertEqual((self.stages[1].status, self.stages[1].started_on), ("doing", date(2026, 1, 5)))

    def test_engineer_page(self):
        self.stages[0].status = "done"
        self.stages[0].save()
        Project.objects.filter(pk=self.project_a.pk).update(progress=90)
        self.login(self.engineer)
        r = self.client.get(self.project_a.get_absolute_url())
        self.assertContains(r, "المراحل اللي خلصت تساوي")
        self.assertContains(r, 'aria-pressed="true">خلصت', count=1)

    def test_migration_keeps_what_was_shown(self):
        p = self.project_a
        p.stages.update(budget=0)
        Project.objects.filter(pk=p.pk).update(progress=30)
        import_module("projects.migrations.0006_stage_status").keep_what_was_shown(apps, None)
        self.assertEqual(list(p.stages.values_list("status", flat=True)), ["done", "done", "doing"] + ["todo"] * 5)
