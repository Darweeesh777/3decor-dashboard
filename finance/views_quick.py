import uuid

from django.conf import settings
from django.contrib import messages
from django.db import transaction
from django.db.models import Count, Max, ProtectedError
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.decorators import engineer_required
from projects.formatting import format_amount

from .forms import ItemForm, KeywordForm, PhraseForm
from .models import CategoryKeyword, Expense, ExpenseItem, ItemPhrase, QuickEntrySubmission
from .quick_entry import MAX_DRAFTS, MAX_TEXT, QuickTextForm, blank_card, bound_forms, forms_for, new_token, parse_text, receipt_fields, save_drafts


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
def receipt_entry(request):
    """One empty card. The browser reads the photo by itself, asks `receipt_read` what the text means, and fills the card."""
    return render(request, "finance/quick.html", {"cards": [blank_card()], "token": new_token(), "text": "", "photo": True,
                                                  "lang_dir": settings.STATIC_URL + "vendor/tesseract"})


@engineer_required
@require_POST
def receipt_read(request):
    """Text read from a photo → card fields. Saves nothing, and the photo itself is not sent here."""
    return JsonResponse(receipt_fields(request.POST.getlist("text")))


@engineer_required
@require_POST
def quick_confirm(request):
    text = request.POST.get("text", "")[:MAX_TEXT]
    cards = bound_forms(request.POST, request.FILES)
    try:
        token = uuid.UUID(request.POST.get("token", ""))
    except ValueError:
        token = None
    if not token or not cards:
        messages.error(request, "الصفحة دي مش صالحة. اكتب المصروف من جديد.")
        return redirect("quick_entry")
    if QuickEntrySubmission.objects.filter(token=token).exists():  # before the checks: its own records would look like repeats
        messages.info(request, "الكلام ده اتسجل قبل كده، ومفيش حاجة اتسجلت تاني.")
        return redirect("transactions")
    valid = [c.is_valid() for c in cards]  # check every card, not only up to the first mistake
    if not all(valid):
        return render(request, "finance/quick.html", {"cards": cards, "token": token, "text": text, "has_errors": True, "lost_files": bool(request.FILES),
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


def _lists(item=None):
    """Back to the lists page, with the panel that was just used left open."""
    url = reverse("keywords")
    return redirect(f"{url}?open={item.pk}#item-{item.pk}" if item else url)


def _first_error(form):
    return next(iter(form.errors.values()))[0]


@engineer_required
def keywords(request):
    """The lists behind expenses: items, their suggested descriptions, and the words quick entry recognizes.

    Adding a word that already exists changes its item and category.
    """
    form = KeywordForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        CategoryKeyword.objects.update_or_create(key=form.key, defaults={k: d[k] for k in ("word", "item", "category")})
        meaning = " · ".join(filter(None, [d["item"] and d["item"].name, d["category"] and Expense.Category(d["category"]).label]))
        messages.success(request, f"تم: {d['word']} = {meaning}.")
        return _lists(d["item"])
    opened = request.POST.get("item") or request.GET.get("open", "")
    return render(request, "finance/keywords.html", {
        "items": ExpenseItem.objects.annotate(used=Count("expenses")).prefetch_related("phrases", "keywords"),
        "general_phrases": ItemPhrase.objects.filter(item=None),
        "general_words": CategoryKeyword.objects.filter(item=None),
        "categories": Expense.Category.choices,
        "error": _first_error(form) if form.is_bound and form.errors else "",
        "opened": int(opened) if opened.isdigit() else 0,
    })


@engineer_required
@require_POST
def keyword_delete(request, pk):
    word = get_object_or_404(CategoryKeyword.objects.select_related("item"), pk=pk)
    word.delete()
    messages.success(request, f"تم حذف «{word.word}».")
    return _lists(word.item)


@engineer_required
@require_POST
def item_add(request):
    form = ItemForm(request.POST)
    if not form.is_valid():
        messages.error(request, _first_error(form))
        return _lists()
    last = ExpenseItem.objects.exclude(order=ExpenseItem.LAST).aggregate(m=Max("order"))["m"] or 0
    form.instance.order = min(last + 1, ExpenseItem.LAST - 1)
    item = form.save()
    messages.success(request, f"تمت إضافة بند «{item.name}».")
    return _lists(item)


@engineer_required
@require_POST
def item_rename(request, pk):
    item = get_object_or_404(ExpenseItem, pk=pk)
    form = ItemForm(request.POST, instance=item)
    if form.is_valid():
        form.save()
        messages.success(request, f"اسم البند بقى «{item.name}».")
    else:
        messages.error(request, _first_error(form))
    return _lists(item)


@engineer_required
@require_POST
def item_delete(request, pk):
    """Only an item with no expenses can go. Its words keep their category, if they have one."""
    item = get_object_or_404(ExpenseItem, pk=pk)
    try:
        with transaction.atomic():
            item.keywords.filter(category="").delete()
            item.delete()
    except ProtectedError:
        messages.error(request, f"«{item.name}» عليه مصروفات مسجلة، فماينفعش يتحذف. تقدر تغيّر اسمه.")
        return _lists(item)
    messages.success(request, f"تم حذف بند «{item.name}».")
    return _lists()


@engineer_required
@require_POST
def phrase_add(request):
    form = PhraseForm(request.POST)
    if not form.is_valid():
        messages.error(request, _first_error(form))
        return _lists()
    d = form.cleaned_data
    if ItemPhrase.objects.filter(item=d["item"], text=d["text"]).exists():
        messages.info(request, f"«{d['text']}» موجود بالفعل.")
    else:
        form.save()
        messages.success(request, f"تمت إضافة «{d['text']}».")
    return _lists(d["item"])


@engineer_required
@require_POST
def phrase_delete(request, pk):
    phrase = get_object_or_404(ItemPhrase.objects.select_related("item"), pk=pk)
    phrase.delete()
    messages.success(request, f"تم حذف «{phrase.text}».")
    return _lists(phrase.item)
