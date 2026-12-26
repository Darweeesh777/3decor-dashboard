import datetime
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from decimal import Decimal


@dataclass(frozen=True)
class ProjectName:
    id: int
    name: str
    client: str


# The reasons a parser gives when the text says nothing at all about a field. An unclear mention needs another reason:
# quick entry fills these in by itself (today, cash, installment), but never something the engineer said unclearly.
NOT_MENTIONED = {"date": "التاريخ مش مذكور.", "method": "طريقة الدفع مش مذكورة.", "payment_type": "اختار نوع الدفعة."}


@dataclass(frozen=True)
class ParseContext:
    """Everything a parser may know. `today` is the date in Cairo; `keywords` maps a word to a category
    (materials, labor...)."""

    today: datetime.date
    projects: list[ProjectName]
    keywords: dict[str, str]
    items: dict[str, int] = field(default_factory=dict)  # word → id of the item (بند) it belongs to


@dataclass
class Draft:
    """One suggested record. A field that was missing or unclear stays empty, with a reason in `issues`."""

    kind: str = ""  # "expense" | "payment"
    amount: Decimal | None = None
    project: int | None = None
    project_options: list[int] = field(default_factory=list)  # several possible projects: the engineer chooses
    item: int | None = None
    category: str = ""
    payment_type: str = ""
    date: datetime.date | None = None
    method: str = ""
    description: str = ""
    issues: dict[str, str] = field(default_factory=dict)


class EntryParser(ABC):
    @abstractmethod
    def parse(self, text: str, context: ParseContext) -> list[Draft]:
        """Drafts in the order they were mentioned; an empty list when nothing was understood."""
