"""Development data: one engineer, six clients, six projects with schedules, payments, expenses and images.

    python manage.py seed_demo            # add demo data (skips if it already exists)
    python manage.py seed_demo --reset    # delete demo data only, then recreate it

Only records marked is_demo are ever deleted. Real company records are never touched.
"""
import os
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from finance.models import Expense, Method, Payment
from projects.models import Project, ProjectImage, Room

DEMO_DIR = Path(settings.BASE_DIR) / "static" / "img" / "demo"
DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD", "3decor-demo")

ROOMS = {"living": "المعيشة", "kitchen": "المطبخ والسفرة", "bed": "النوم الرئيسية", "dining": "السفرة", "bath": "الحمام", "study": "غرفة المكتب", "living-raw": "المعيشة قبل البدء"}
# Room labels on the demo apartment model (positions from the approved design).
HOTSPOTS = {"living": (33, 47.3), "kitchen": (61, 68), "bed": (45.5, 29.5), "bath": (60.7, 40), "study": (78, 50)}

AR_MONTHS = {"يناير": 1, "فبراير": 2, "مارس": 3, "أبريل": 4, "مايو": 5, "يونيو": 6, "يوليو": 7, "أغسطس": 8, "سبتمبر": 9, "أكتوبر": 10, "نوفمبر": 11, "ديسمبر": 12}

CLIENTS = [
    ("karim.mansour", "كريم منصور", "0100 482 3391"),
    ("hala.elsayed", "د. هالة السيد", "0122 715 0486"),
    ("mahmoud.fathy", "محمود فتحي", "0111 260 9934"),
    ("nourhan.adel", "نورهان عادل", "0127 903 1158"),
    ("sherif.wahba", "شريف وهبة", "0106 334 7720"),
    ("rania.gamal", "رانيا جمال", "0155 218 6643"),
]

# name, client index, address, area, contract, progress, image, installment shares, paid count, due dates, spent
PROJECTS = [
    ("شقة التجمع الخامس", 0, "الحي الخامس، التجمع الخامس، القاهرة الجديدة", 180, 1850000, 70, "living",
     [25, 20, 20, 20, 15], 3, ["12 يونيو", "3 أغسطس", "28 سبتمبر", "10 يناير", "25 فبراير"], 1080000),
    ("دوبلكس الشيخ زايد", 1, "بيفرلي هيلز، الشيخ زايد، الجيزة", 310, 3200000, 48, "dining",
     [25, 25, 20, 20, 10], 2, ["2 يوليو", "15 سبتمبر", "5 يناير", "20 مارس", "10 مايو"], 1742000),
    ("شقة مدينة نصر", 2, "الحي السابع، مدينة نصر، القاهرة", 145, 980000, 91, "bed",
     [30, 30, 30, 10], 3, ["4 مايو", "20 يوليو", "8 أكتوبر", "18 يناير"], 731000),
    ("شقة المعادي", 3, "دجلة، المعادي، القاهرة", 165, 1420000, 37, "bath",
     [40, 20, 25, 15], 1, ["1 سبتمبر", "17 ديسمبر", "25 فبراير", "30 أبريل"], 604500),
    ("شقة 6 أكتوبر", 4, "الحي المتميز، مدينة 6 أكتوبر، الجيزة", 130, 1150000, 14, "study",
     [30, 25, 30, 15], 1, ["20 نوفمبر", "30 يناير", "15 أبريل", "20 يونيو"], 198000),
    ("بنتهاوس هليوبوليس", 5, "الكوربة، مصر الجديدة، القاهرة", 260, 2600000, 74, "kitchen",
     [25, 25, 20, 20, 10], 3, ["10 مايو", "22 يوليو", "24 ديسمبر", "8 فبراير", "28 مارس"], 1544000),
]
STAGE_SPEND_P0 = [92000, 168500, 231000, 58500, 342000, 188000, 0, 0]  # the design's breakdown for the first project
EXPENSE_TEXT = {
    "مباني": [("materials", "طوب وأسمنت"), ("labor", "مصنعية مباني")],
    "محارة": [("materials", "مواد محارة"), ("labor", "معلّم محارة")],
    "تأسيس": [("materials", "كابلات ومواسير السويدي"), ("labor", "تأسيس كهرباء وسباكة")],
    "عزل": [("materials", "مواد عزل حمامات"), ("labor", "مصنعية عزل")],
    "أرضيات": [("materials", "بورسلين أرضيات"), ("labor", "مصنعية تركيب أرضيات")],
    "دهانات": [("materials", "خامات دهان"), ("labor", "معلّم جبس بورد")],
    "نجارة": [("materials", "مفصلات ومقابض"), ("labor", "ورشة النجارة")],
    "تسليم": [("transport", "نقل مخلفات"), ("other", "تنظيف نهائي")],
}


def parse_ar_date(text, ref_year):
    day, month = text.split()
    m = AR_MONTHS[month]
    year = ref_year if m >= 5 else ref_year + 1  # schedules run from mid-year into next year
    return date(year, m, int(day))


class Command(BaseCommand):
    help = "Create (or recreate with --reset) development demo data."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete existing demo records first.")
        parser.add_argument("--force", action="store_true", help="Allow running with DJANGO_DEBUG=0.")

    def handle(self, *args, reset=False, force=False, **kw):
        if not settings.DEBUG and not force:
            raise CommandError("seed_demo is for development. Use --force to run it with DJANGO_DEBUG=0.")
        if reset:
            self.reset()
        if Project.objects.filter(is_demo=True).exists():
            self.stdout.write(self.style.WARNING("Demo data already exists. Use --reset to recreate it."))
            return
        with transaction.atomic():
            self.create()
        self.stdout.write(self.style.SUCCESS("Demo data created."))
        self.stdout.write(f"  Engineer: engineer / {DEMO_PASSWORD}")
        self.stdout.write(f"  Clients:  {', '.join(c[0] for c in CLIENTS)} / {DEMO_PASSWORD}")

    def reset(self):
        demo = Project.objects.filter(is_demo=True)
        Payment.objects.filter(project__in=demo).delete()
        Expense.objects.filter(project__in=demo).delete()
        for p in demo:
            for img in p.images.all():
                img.image.delete(save=False)
            for f in ("cover_image", "before_image", "model_raw", "model_done"):
                getattr(p, f).delete(save=False)
        demo.delete()
        User.objects.filter(is_demo=True).delete()
        self.stdout.write("Demo data removed.")

    def _file(self, key):
        path = DEMO_DIR / f"{key}.webp"
        return File(path.open("rb"), name=f"{key}.webp")

    def create(self):
        today = timezone.localdate()
        ref_year = today.year if today.month >= 5 else today.year - 1

        if not User.objects.filter(username="engineer").exists():
            eng = User(username="engineer", full_name="م. أحمد درويش", role=User.Role.ENGINEER, is_demo=True, phone="0100 000 0000")
            eng.set_password(DEMO_PASSWORD)
            eng.save()
        eng = User.objects.get(username="engineer")

        clients = []
        for username, name, phone in CLIENTS:
            u, created = User.objects.get_or_create(username=username, defaults={"full_name": name, "phone": phone, "role": User.Role.CLIENT, "is_demo": True})
            if created:
                u.set_password(DEMO_PASSWORD)
                u.save()
            clients.append(u)

        for i, (name, ci, address, area, contract, progress, img, shares, paid_n, dues, spent) in enumerate(PROJECTS):
            due_dates = [parse_ar_date(d, ref_year) for d in dues]
            status = Project.Status.COMPLETED if progress >= 100 else Project.Status.IN_PROGRESS
            if i == 4:
                status = Project.Status.NEW if progress < 20 else status
            p = Project(name=name, client=clients[ci], address=address, area=Decimal(area), contract_value=Decimal(contract),
                        start_date=due_dates[0], expected_end_date=due_dates[-1], status=status, progress=progress, is_demo=True,
                        notes="تشطيب كامل حسب التصميم المعتمد." if i == 0 else "")
            p.save()
            p.cover_image.save(f"{img}.webp", self._file(img), save=False)
            if i == 0:
                p.before_image.save("living-raw.webp", self._file("living-raw"), save=False)
            p.save()
            p.create_default_stages()

            # installment schedule exactly as in the design
            from projects.models import Installment
            amounts = [Decimal(contract) * s / 100 for s in shares]
            for order, (amt, due) in enumerate(zip(amounts, due_dates)):
                Installment.objects.create(project=p, order=order, amount=amt, due_date=due)
            for order in range(paid_n):
                Payment.objects.create(
                    project=p, amount=amounts[order], date=min(due_dates[order], today),
                    payment_type=Payment.Type.DEPOSIT if order == 0 else Payment.Type.INSTALLMENT,
                    method=Method.BANK if order % 2 == 0 else Method.CHEQUE,
                    description=f"الدفعة {['الأولى', 'الثانية', 'الثالثة', 'الرابعة', 'الخامسة'][order]}", created_by=eng)

            # expenses per stage, spread over the time each stage was worked on
            stages, before, total_b = [], 0.0, float(sum(s.budget for s in p.stages.all()))
            for s in p.stages.all():
                width = float(s.budget) / total_b * 100
                d = max(0.0, min(1.0, (progress - before) / width))
                before += width
                s.status = s.Status.DONE if d == 1 or progress == 100 else s.Status.DOING if d else s.Status.TODO
                s.save(update_fields=["status"])
                stages.append((s, d))
            if i == 0:
                per_stage = [Decimal(v) for v in STAGE_SPEND_P0]
                per_stage[5] += Decimal(spent) - sum(per_stage)
            else:
                weights = [s.budget * Decimal(str(d)) for s, d in stages]
                total_w = sum(weights) or Decimal(1)
                per_stage = [(w / total_w * Decimal(spent) / 500).quantize(Decimal("1")) * 500 for w in weights]
                per_stage[max(range(len(per_stage)), key=lambda k: per_stage[k])] += Decimal(spent) - sum(per_stage)
            span = max((today - p.start_date).days, 30)
            done_so_far = 0.0
            for (stage, d), amount in zip(stages, per_stage):
                if amount <= 0:
                    continue
                share = stage.budget / sum(s.budget for s, _ in stages)
                start_f, end_f = done_so_far, done_so_far + float(share) * d
                done_so_far += float(share)
                parts = EXPENSE_TEXT.get(stage.name, [("materials", stage.name)])
                first = (amount * Decimal("0.6") / 500).quantize(Decimal("1")) * 500
                split = [first, amount - first] if len(parts) > 1 else [amount]
                for j, (part, (cat, text)) in enumerate(zip(split, parts)):
                    frac = start_f + (end_f - start_f) * (0.35 + 0.5 * j)
                    progress_frac = min(frac / max(progress / 100, 0.01), 1.0)
                    when = p.start_date + timedelta(days=int(span * progress_frac))
                    Expense.objects.create(project=p, stage=stage, amount=part.quantize(Decimal("0.01")), date=min(when, today),
                                           category=cat, description=text, method=Method.CASH if cat == "labor" else Method.BANK, created_by=eng)

            gallery = [img, "living-raw"] + [k for k in ("living", "kitchen", "bed", "dining", "bath", "study") if k != img]
            for order, key in enumerate(gallery[: 7 if i == 0 else 4]):
                im = ProjectImage(project=p, caption=ROOMS[key], order=order, shared_with_client=True)
                if i == 0 and key in HOTSPOTS:
                    im.room = Room.objects.create(project=p, name=ROOMS[key], x=HOTSPOTS[key][0], y=HOTSPOTS[key][1], order=order)
                im.image.save(f"{key}.webp", self._file(key), save=False)
                im.save()
