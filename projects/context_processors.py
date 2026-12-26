NAV_SECTIONS = {
    "dashboard": "home",
    "project_list": "projects", "project_new": "projects", "project_detail": "projects", "project_edit": "projects", "project_rooms": "projects",
    "transactions": "money", "txn_new": "money", "txn_detail": "money", "txn_edit": "money", "finance_settings": "money", "activity_log": "money",
    "quick_entry": "money", "quick_confirm": "money", "keywords": "money", "no_receipt": "money", "receipt_entry": "money",
    "clients": "clients", "client_new": "clients", "client_detail": "clients", "client_edit": "clients",
    "portal_home": "mine", "portal_payments": "pays", "portal_spending": "spending",
}


def nav(request):
    """Active menu section, plus the data the shared payment/expense dialog needs on engineer pages."""
    match = getattr(request, "resolver_match", None)
    ctx = {"nav": NAV_SECTIONS.get(match.url_name if match else "", "")}
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated or not user.is_engineer:
        return ctx
    from finance.forms import ExpenseForm, PaymentForm
    from finance.models import ItemPhrase
    from finance.services import with_totals
    from projects.models import Project

    projects = with_totals(Project.objects.select_related("client").prefetch_related("stages")).order_by("name")
    data = {
        p.pk: {"name": p.name, "client": p.client.display_name, "net": float(p.collected - p.spent),
               "stages": [[s.pk, s.name] for s in p.stages.all()]}
        for p in projects
    }
    phrases = {}
    for item, text in ItemPhrase.objects.values_list("item", "text"):
        phrases.setdefault(item or "all", []).append(text)
    return {
        **ctx,
        "txn_phrases": phrases,
        "txn_projects": projects,
        "txn_data": data,
        "txn_payment_form": PaymentForm(prefix="pay"),
        "txn_expense_form": ExpenseForm(prefix="exp"),
    }
