"""Every financial figure in the app comes from here, computed from recorded payments and expenses.

Nothing is stored twice: totals are sums over the transaction tables, and an installment's paid
status is derived from how much the client has paid so far.
"""
from collections import OrderedDict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from itertools import chain

from django.db.models import Count, DecimalField, OuterRef, Subquery, Sum, Value
from django.db.models.functions import Coalesce, TruncMonth
from django.utils import timezone

from projects.formatting import CENT
from projects.models import Project

from .models import CompanySettings, Expense, ExpenseItem, Payment

ZERO = Decimal("0")
MONTHS_AR = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
_money = DecimalField(max_digits=16, decimal_places=2)


def _sum_subquery(model):
    return Coalesce(
        Subquery(
            model.objects.filter(project=OuterRef("pk")).values("project").annotate(t=Sum("amount")).values("t")[:1],
            output_field=_money,
        ),
        Value(ZERO),
        output_field=_money,
    )


def with_totals(qs=None):
    """Annotate projects with `collected` and `spent` (subqueries, so no double counting from joins)."""
    qs = Project.objects.all() if qs is None else qs
    return qs.annotate(collected=_sum_subquery(Payment), spent=_sum_subquery(Expense))


def project_summary(project):
    """`remaining` and `paid_pct` are None for a project with no contract value: there is no total to compare with."""
    contract = project.contract_value
    collected = project.payments.aggregate(t=Sum("amount"))["t"] or ZERO
    spent = project.expenses.aggregate(t=Sum("amount"))["t"] or ZERO
    return {
        "contract": contract,
        "collected": collected,
        "spent": spent,
        "remaining": max(contract - collected, ZERO) if contract else None,
        "net": collected - spent,
        "paid_pct": float(collected / contract * 100) if contract else None,
    }


def company_fee(project, summary):
    """What the company takes for the project. Internal: never part of `client_summary`.

    A percentage is worked out from what was spent so far. A fixed fee has no figure of its own: the engineer
    records each amount as an ordinary expense, so it is already inside `spent`.
    """
    if project.fee_type != Project.Fee.PERCENT:
        return {"type": project.fee_type}
    amount = (summary["spent"] * project.fee_percent / 100).quantize(CENT, ROUND_HALF_UP)
    return {"type": project.fee_type, "percent": project.fee_percent, "amount": amount, "net": summary["net"] - amount}


def similar_expenses(project, amount, date, exclude=None):
    """Expenses that may be the same one recorded twice: same project, amount and date."""
    qs = Expense.objects.filter(project=project, amount=amount, date=date).select_related("project", "item", "created_by")
    return list(qs.exclude(pk=exclude) if exclude else qs)


def without_receipt():
    return Expense.objects.filter(receipt="")


def client_summary(project):
    """What a client may see: no expenses, no net, no internal costs."""
    s = project_summary(project)
    return {k: s[k] for k in ("contract", "collected", "remaining", "paid_pct")}


def client_spending(project):
    """What a client may see of the spending, when the engineer allows it for the project: item, text, date and amount.

    Plain values only, so notes, receipts, payment method and the company's percentage cannot reach the page."""
    groups = {}
    for e in project.expenses.select_related("item").order_by("-date", "-id"):
        g = groups.setdefault(e.item_id, {"name": e.item.name if e.item_id else "أخرى", "total": ZERO, "rows": []})
        g["total"] += e.amount
        g["rows"].append({"date": e.date, "text": e.label, "amount": e.amount})
    items = sorted(groups.values(), key=lambda g: -g["total"])
    for g in items:
        g["pct"] = float(g["total"] / items[0]["total"] * 100)
    return {"items": items, "total": sum((g["total"] for g in items), ZERO), "count": sum(len(g["rows"]) for g in items)}


def company_summary():
    collected = Payment.objects.aggregate(t=Sum("amount"))["t"] or ZERO
    spent = Expense.objects.aggregate(t=Sum("amount"))["t"] or ZERO
    opening = CompanySettings.load().opening_balance
    return {
        "projects": Project.objects.count(),
        "active": Project.objects.exclude(status=Project.Status.COMPLETED).count(),
        "collected": collected,
        "spent": spent,
        "opening": opening,
        "balance": opening + collected - spent,
    }


def status_counts():
    counts = OrderedDict((value, {"label": label, "count": 0}) for value, label in Project.Status.choices)
    for row in Project.objects.values("status").annotate(n=Count("id")):
        counts[row["status"]]["count"] = row["n"]
    return counts


def installment_schedule(project, today=None):
    """Installments with status: paid / next / late / later, matched against total collected."""
    today = today or timezone.localdate()
    paid_total = project.payments.aggregate(t=Sum("amount"))["t"] or ZERO
    rows, running, next_found = [], ZERO, False
    for inst in project.installments.all():
        running += inst.amount
        if paid_total >= running:
            state = "paid"
        elif not next_found:
            next_found = True
            covered = max(paid_total - (running - inst.amount), ZERO)
            state = "late" if inst.due_date < today else "next"
            rows.append({"inst": inst, "state": state, "outstanding": inst.amount - covered,
                         "late_days": (today - inst.due_date).days if state == "late" else 0})
            continue
        else:
            state = "later"
        rows.append({"inst": inst, "state": state, "outstanding": ZERO if state == "paid" else inst.amount, "late_days": 0})
    return rows


def next_installment(project, today=None):
    for row in installment_schedule(project, today):
        if row["state"] in ("next", "late"):
            return row
    return None


def due_installments(limit=5, today=None):
    rows = []
    for p in Project.objects.exclude(status=Project.Status.COMPLETED).prefetch_related("installments"):
        n = next_installment(p, today)
        if n:
            rows.append({"project": p, **n})
    rows.sort(key=lambda r: (r["state"] != "late", r["inst"].due_date))
    return rows[:limit]


def stage_spending(project):
    """Spending per stage next to its budget, plus anything recorded without a stage."""
    spent = {row["stage"]: row["t"] for row in project.expenses.values("stage").annotate(t=Sum("amount"))}
    rows = []
    for stage in project.stages.all():
        s = spent.get(stage.pk, ZERO)
        rows.append({
            "stage": stage, "spent": s, "budget": stage.budget,
            "over": s - stage.budget if stage.budget and s > stage.budget + 400 else ZERO,
            "pct": float(min(s / stage.budget * 100, 100)) if stage.budget else 0.0,
        })
    return rows, spent.get(None, ZERO)


def item_spending(project):
    """Spending per item (بند), largest first, split into materials, labor and the rest."""
    names = dict(ExpenseItem.objects.values_list("pk", "name"))
    rows = {}
    for r in project.expenses.order_by().values("item", "category").annotate(t=Sum("amount")):
        row = rows.setdefault(r["item"], {"id": r["item"], "name": names.get(r["item"], "بدون بند"),
                                          "total": ZERO, "materials": ZERO, "labor": ZERO, "rest": ZERO})
        row["total"] += r["t"]
        row[r["category"] if r["category"] in ("materials", "labor") else "rest"] += r["t"]
    out = sorted(rows.values(), key=lambda r: -r["total"])
    for r in out:
        r["pct"] = float(r["total"] / out[0]["total"] * 100)
    return out


def monthly_flow(months=6, today=None):
    today = today or timezone.localdate()
    keys = []
    y, m = today.year, today.month
    for _ in range(months):
        keys.append(date(y, m, 1))
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    keys.reverse()
    start = keys[0]

    def by_month(model):
        qs = model.objects.filter(date__gte=start).annotate(mo=TruncMonth("date")).values("mo").annotate(t=Sum("amount"))
        return {row["mo"]: row["t"] for row in qs}

    inc, out = by_month(Payment), by_month(Expense)
    rows = [{"month": k, "label": MONTHS_AR[k.month - 1], "in": inc.get(k, ZERO), "out": out.get(k, ZERO)} for k in keys]
    peak = max([r["in"] for r in rows] + [r["out"] for r in rows] + [ZERO]) or Decimal(1)
    for r in rows:
        r["in_pct"] = float(r["in"] / peak * 100)
        r["out_pct"] = float(r["out"] / peak * 100)
        r["diff"] = r["in"] - r["out"]
    return rows


def recent_transactions(limit=8, project=None):
    pays = Payment.objects.select_related("project")
    exps = Expense.objects.select_related("project", "item", "stage")
    if project is not None:
        pays, exps = pays.filter(project=project), exps.filter(project=project)
    items = sorted(chain(pays.order_by("-date", "-id")[:limit], exps.order_by("-date", "-id")[:limit]),
                   key=lambda t: (t.date, t.created_at), reverse=True)
    return items[:limit]
