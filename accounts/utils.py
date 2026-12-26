"""Helpers for creating client accounts: username suggestions and initial passwords."""
import re
import secrets
import unicodedata

# Egyptian-style transliteration (ج → g) so suggestions read the way clients say their names.
AR_TO_LATIN = {
    "ا": "a", "أ": "a", "إ": "e", "آ": "a", "ء": "", "ئ": "e", "ؤ": "o",
    "ب": "b", "ت": "t", "ث": "th", "ج": "g", "ح": "h", "خ": "kh", "د": "d",
    "ذ": "z", "ر": "r", "ز": "z", "س": "s", "ش": "sh", "ص": "s", "ض": "d",
    "ط": "t", "ظ": "z", "ع": "a", "غ": "gh", "ف": "f", "ق": "k", "ك": "k",
    "ل": "l", "م": "m", "ن": "n", "ه": "h", "و": "o", "ي": "y", "ى": "a",
    "ة": "a", "ـ": "",
}
TITLES = {"أ", "ا", "د", "م", "مهندس", "دكتور", "استاذ", "أستاذ", "مدام", "mr", "mrs", "ms", "dr", "eng"}

# No 0/O, 1/l/I: initial passwords are read aloud or typed from a phone screen.
PASSWORD_ALPHABET = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKMNPQRSTUVWXYZ23456789"


# Usual spellings of common Egyptian names; anything else falls back to letter-by-letter transliteration.
COMMON_NAMES = {
    "احمد": "ahmed", "محمد": "mohamed", "محمود": "mahmoud", "مصطفى": "mostafa", "مصطفي": "mostafa", "درويش": "darwish",
    "علي": "ali", "على": "ali", "حسن": "hassan", "حسين": "hussein", "عمر": "omar", "يوسف": "youssef", "ابراهيم": "ibrahim",
    "خالد": "khaled", "كريم": "karim", "منى": "mona", "سارة": "sara", "ساره": "sara", "فاطمة": "fatma", "نورهان": "nourhan",
    "هالة": "hala", "رانيا": "rania", "ياسمين": "yasmin", "عبدالله": "abdallah", "عبد": "abd", "السيد": "elsayed",
    "شريف": "sherif", "مريم": "mariam", "امل": "amal", "هاني": "hany", "طارق": "tarek", "وليد": "waleed", "سامي": "samy",
    "عادل": "adel", "جمال": "gamal", "فتحي": "fathy", "منصور": "mansour", "حاتم": "hatem", "نور": "nour", "هشام": "hesham",
    "ايمن": "ayman", "اسلام": "islam", "مينا": "mina", "بيتر": "peter", "مارك": "mark", "جورج": "george", "رامي": "ramy",
    "شيماء": "shaimaa", "دينا": "dina", "ريهام": "reham", "اسماء": "asmaa", "هبة": "heba", "نادية": "nadia", "سلمى": "salma",
    "عمرو": "amr", "زياد": "ziad", "مازن": "mazen", "تامر": "tamer", "شادي": "shady", "وهبة": "wahba", "فؤاد": "fouad",
}


def _normalize_ar(word):
    return word.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")


def transliterate(text):
    key = _normalize_ar(text)
    if key in COMMON_NAMES:
        return COMMON_NAMES[key]
    if key.startswith("ال") and len(key) > 3:
        rest = key[2:]
        return "el" + COMMON_NAMES.get(rest, transliterate(rest))
    out = []
    for ch in text:
        if ch in AR_TO_LATIN:
            out.append(AR_TO_LATIN[ch])
        else:
            out.append(ch)
    text = "".join(out)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return text


def base_username(full_name):
    words = [w.strip(".").strip() for w in re.split(r"\s+", full_name or "") if w.strip(".").strip()]
    words = [w for w in words if w.lower() not in TITLES]
    latin = "".join(transliterate(w) for w in words[:3]).lower()
    latin = re.sub(r"[^a-z0-9]", "", latin)
    return latin[:24] or "client"


def suggest_username(full_name, exclude_pk=None):
    """`Ahmed Darwesh` → `ahmeddarwesh`; adds 2, 3, … when the name is taken."""
    from .models import User

    base = base_username(full_name)
    candidate, n = base, 1
    qs = User.objects.all()
    if exclude_pk:
        qs = qs.exclude(pk=exclude_pk)
    while qs.filter(username__iexact=candidate).exists():
        n += 1
        candidate = f"{base}{n}"
    return candidate


def generate_password(length=10):
    """Random, independent of the client's name, always mixing letters and digits."""
    while True:
        pw = "".join(secrets.choice(PASSWORD_ALPHABET) for _ in range(length))
        if any(c.isdigit() for c in pw) and any(c.islower() for c in pw) and any(c.isupper() for c in pw):
            return f"{pw[:5]}-{pw[5:]}"
