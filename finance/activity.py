"""The only way the app writes payments and expenses, so that every change reaches the activity history.

Each function saves the record and its log entry in one database transaction: either both happen or neither.
"""
from django.db import transaction

from .models import ActivityLog, Expense, Payment

FIELDS = {
    "payment": ["amount", "project", "payment_type", "date", "method", "description", "notes", "receipt", "source_text"],
    "expense": ["amount", "project", "item", "category", "stage", "date", "method", "description", "notes", "receipt", "source_text"],
}
LINKED = ("project", "item", "stage")
MODELS = {"payment": Payment, "expense": Expense}


def kind_of(obj):
    return "payment" if isinstance(obj, Payment) else "expense"


def _raw(obj, name):
    if name in LINKED:
        return getattr(obj, f"{name}_id")
    if name == "receipt":
        return obj.receipt.name if obj.receipt else ""
    return getattr(obj, name)


def _text(obj, name):
    """The value as readable text. Names are copied, so later renames do not rewrite history."""
    value = getattr(obj, name)
    if value in (None, ""):
        return ""
    if name == "amount":
        return f"{value:.2f}"
    if name == "date":
        return value.isoformat()
    if name == "receipt":
        return value.name.rsplit("/", 1)[-1] if value else ""
    if name in LINKED:
        return value.name
    display = getattr(obj, f"get_{name}_display", None)
    return str(display() if display else value)


def snapshot(obj):
    return {name: (_raw(obj, name), _text(obj, name)) for name in FIELDS[kind_of(obj)]}


def _texts(snap):
    return {name: text for name, (_, text) in snap.items() if text}


def _log(action, obj, user, old, new, previous_project=None):
    return ActivityLog.objects.create(
        user=user, user_name=user.display_name if user else "",
        action=action, kind=kind_of(obj), object_id=obj.pk, label=obj.label, amount=obj.amount,
        project=obj.project, project_name=obj.project.name, previous_project=previous_project,
        old_values=old, new_values=new,
    )


def _locked(obj):
    return type(obj).objects.select_for_update().get(pk=obj.pk)


@transaction.atomic
def create_transaction(obj, user):
    obj.created_by = user
    obj.save()
    obj.refresh_from_db()
    _log(ActivityLog.Action.CREATE, obj, user, {}, _texts(snapshot(obj)))
    return obj


@transaction.atomic
def update_transaction(obj, user):
    """`obj` carries the new values; the old ones are read from the database, not from memory."""
    before = _locked(obj)
    old = snapshot(before)
    obj.save()
    obj.refresh_from_db()
    new = snapshot(obj)
    changed = [name for name in new if old[name][0] != new[name][0]]
    if changed:
        moved = before.project if before.project_id != obj.project_id else None
        _log(ActivityLog.Action.UPDATE, obj, user,
             {n: old[n][1] for n in changed}, {n: new[n][1] for n in changed}, previous_project=moved)
    return obj


@transaction.atomic
def delete_transaction(obj, user):
    current = _locked(obj)
    _log(ActivityLog.Action.DELETE, current, user, _texts(snapshot(current)), {})
    receipt = current.receipt
    current.delete()
    if receipt:  # remove the file only once the deletion is final
        transaction.on_commit(lambda: receipt.storage.delete(receipt.name))


@transaction.atomic
def log_stage_removal(stages, user):
    """Deleting a project stage clears it from its expenses; record that change on each of them."""
    for expense in Expense.objects.filter(stage__in=stages).select_related("project", "stage"):
        _log(ActivityLog.Action.UPDATE, expense, user, {"stage": expense.stage.name}, {"stage": ""})
