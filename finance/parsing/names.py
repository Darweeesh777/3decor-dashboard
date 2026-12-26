"""Finds which project a sentence talks about. A name must match exactly (after spelling normalization):
an unknown name gives no project, and a name that fits several projects gives a list to choose from."""
from dataclasses import dataclass, field

from .text import normalize, one_edit_apart, same_sound, variants, without_al

PLACE = {"شقه", "فيلا", "دوبلكس", "بنتهاوس", "مشروع", "شاليه", "عماره", "تاونهاوس", "ستوديو", "روف"}
PLACE_IF_NAMED = {"مكتب", "محل", "عياده", "مطعم", "معرض"}  # also ordinary words: "من محل الحاج سيد"
TITLES = {"استاذ", "استاذه", "مدام", "مهندس", "مهندسه", "دكتور", "دكتوره", "باشمهندس", "بشمهندس", "حاج", "حاجه", "انسه", "عميل", "عميله", "مستر"}
CREW = {"عم", "اسطي", "اسطا", "معلم", "ورشه", "مقاول"}  # "الأسطى محمود" is a worker, not the client Mahmoud
ORDINALS = {"اول", "اولي", "تاني", "تانيه", "تالت", "تالته", "رابع", "رابعه", "خامس", "خامسه", "سادس", "سابع", "تامن", "تاسع", "عاشر"}
WEAK = ORDINALS | {"جديد", "جديده", "قديم", "قديمه", "كبير", "كبيره", "صغير", "شيخ", "حاج", "مدينه", "شارع", "كمبوند"}
SKIP = {"بتاع", "بتاعه", "بتاعت", "بتوع", "ال", "ل"}


@dataclass
class Mention:
    """ids: the projects it may be (one = clear). unknown: a name that is not on the list."""

    ids: set = field(default_factory=set)
    unknown: str = ""


def _close(said, name):
    return said == name or same_sound(said, name) or (len(name) > 4 and one_edit_apart(said, name))


class NameIndex:
    def __init__(self, projects):
        self.projects = []
        everything = {without_al(w) for p in projects for w in normalize(p.name).split()}
        self.places = PLACE | (PLACE_IF_NAMED & everything)
        for p in projects:
            words = normalize(p.name).split()
            client = [w for w in normalize(p.client.replace(".", " ")).split() if len(w) > 1 and without_al(w) not in TITLES]
            self.projects.append({
                "id": p.id, "text": f" {' '.join(words)} ", "place": {without_al(w) for w in words} & self.places,
                "exact": {w for w in words if without_al(w) not in self.places},
                "name": {without_al(w) for w in words if without_al(w) not in self.places},
                "client": {without_al(w) for w in client},
            })
        self.words = set().union(*(p["name"] | p["client"] for p in self.projects)) if projects else set()

    def _forms(self, token):
        return {without_al(v) for v in variants(token.norm)}

    def is_name(self, token):
        return bool(self._forms(token) & self.words)

    def place_of(self, token):
        return next((f for f in (without_al(v) for v in variants(token.norm)) if f in self.places), None)

    def has_sequence(self, first, second):
        return any(f" {first} {second} " in p["text"] for p in self.projects)

    def sequence(self, first, second):
        """Two words that are part of a project's name but may mean something else: offered, not chosen."""
        return Mention({p["id"] for p in self.projects if f" {first.norm} {second.norm} " in p["text"]}, f"{first.text} {second.text}")

    def by_phrase(self, phrase, place=None, clients_only=False):
        """Every word of the phrase has to belong to the same project name or the same client name."""
        def fits(words, test):
            return bool(words) and all(any(test(f, w) for f in self._forms(t) for w in words) for t in phrase)

        found, by_client = {}, set()
        for p in self.projects:
            if not clients_only and fits(p["name"], str.__eq__):
                found[p["id"]] = p
            elif fits(p["client"], str.__eq__):
                found[p["id"]] = p
                by_client.add(p["id"])
        text = " ".join(t.text for t in phrase)
        if not found:
            close = {p["id"] for p in self.projects
                     if fits(p["client"] if clients_only else p["name"] | p["client"], _close)}
            return Mention(close, text)
        if len(found) > 1 and place:
            said = {f for t in phrase for f in self._forms(t)}
            full = [i for i, p in found.items() if i not in by_client and p["place"] == {place} and p["name"] <= said]
            others = [p for i, p in found.items() if i not in full[:1] and (i in by_client or place in p["place"])]
            if len(full) == 1 and not others:
                return Mention({full[0]})
        if len(found) == 1 and place and place != "مشروع":
            (i, p), = found.items()
            if i not in by_client and p["place"] and place not in p["place"]:
                return Mention({i}, text)  # said "شقة", but the project is a "فيلا"
        return Mention(set(found))

    def run_at(self, tokens, i, end):
        """Project words without شقة or مشروع before them: "للتجمع", "في الشيخ زايد". Returns (Mention, next index)."""
        def hits(t):
            forms = variants(t.norm)
            return {p["id"] for p in self.projects if len(t.norm) > 2 and any(f in p["exact"] for f in forms)}

        ids, j, strong = None, i, False
        while j < end and tokens[j].type == "word" and not tokens[j].role:
            h = hits(tokens[j])
            if not h or (ids is not None and not ids & h):
                break
            ids = h if ids is None else ids & h
            strong = strong or not self._forms(tokens[j]) & WEAK
            j += 1
        if not ids or not strong:
            return None
        # "التجمع التالت" when only "التجمع الخامس" exists: a different place, not the nearest one
        if j < end and tokens[j].type == "word" and not tokens[j].role and tokens[j].norm.startswith("ال"):
            return Mention(set(), " ".join(t.text for t in tokens[i:j + 1])), j + 1
        return Mention(ids), j
