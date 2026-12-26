import uuid

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.decorators import engineer_required
from projects.formatting import format_amount

from .forms import KeywordForm
from .models import CategoryKeyword, Expense
from .quick_entry import MAX_DRAFTS, MAX_TEXT, QuickTextForm, bound_forms, forms_for, new_token, parse_text, save_drafts


@engineer_required
def quick_entry(request):
    """Shows the text box, and after sending the text, the draft cards. Saves nothing."""
    form = QuickTextForm(request.POST or None)
    ctx = {"quick_form": form}
    if request.method == "POST" and form.is_valid():
        text = form.cleaned_data["text"]
        drafts = parse_text(text)
        if not drafts:
            form.add_error("text", "مافهمتش مصروف أو دفعة من الكلام ده. اكتب المبلغ واتصرف في إيه.")
        elif len(drafts) > MAX_DRAFTS:
            form.add_error("text", f"الكلام فيه أكتر من {MAX_DRAFTS} حركة. قسّمه على مرتين.")
        else:
            ctx.update(cards=forms_for(drafts), token=new_token(), text=text)
    return render(request, "finance/quick.html", ctx)


@engineer_required
@require_POST
def quick_confirm(request):
    text = request.POST.get("text", "")[:MAX_TEXT]
    cards = bound_forms(request.POST)
    try:
        token = uuid.UUID(request.POST.get("token", ""))
    except ValueError:
        token = None
    if not token or not cards:
        messages.error(request, "الصفحة دي مش صالحة. اكتب المصروف من جديد.")
        return redirect("quick_entry")
    valid = [c.is_valid() for c in cards]  # check every card, not only up to the first mistake
    if not all(valid):
        return render(request, "finance/quick.html", {"cards": cards, "token": token, "text": text, "has_errors": True,
                                                      "quick_form": QuickTextForm(initial={"text": text})})
    if all(c.cleaned_data.get("skip") for c in cards):
        messages.info(request, "كل الحركات مستبعدة، ومفيش حاجة اتسجلت.")
        return redirect("quick_entry")
    saved = save_drafts(cards, token, text, request.user)
    if saved is None:
        messages.info(request, "الكلام ده اتسجل قبل كده، ومفيش حاجة اتسجلت تاني.")
        return redirect("transactions")
    parts = [f"{'مصروف' if isinstance(t, Expense) else 'دفعة'} {format_amount(t.amount)} ج.م على {t.project.name}" for t in saved]
    messages.success(request, "تم تسجيل: " + "، ".join(parts) + ".")
    return redirect("transactions")


@engineer_required
def keywords(request):
    """The words quick entry uses to recognize a category. Adding an existing word changes its category."""
    form = KeywordForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        word, key, category = form.cleaned_data["word"], form.key, form.cleaned_data["category"]
        CategoryKeyword.objects.update_or_create(key=key, defaults={"word": word, "category": category})
        messages.success(request, f"تم: {word} = {Expense.Category(category).label}.")
        return redirect("keywords")
    words = list(CategoryKeyword.objects.all())
    groups = [(label, [w for w in words if w.category == value]) for value, label in Expense.Category.choices]
    return render(request, "finance/keywords.html", {"form": form, "groups": groups})


@engineer_required
@require_POST
def keyword_delete(request, pk):
    word = get_object_or_404(CategoryKeyword, pk=pk)
    word.delete()
    messages.success(request, f"تم حذف «{word.word}».")
    return redirect("keywords")
