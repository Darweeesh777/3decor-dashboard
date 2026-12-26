"""Turns a typed or dictated sentence into draft payments and expenses. Nothing here touches the database.

The app only knows `EntryParser` (base.py). `settings.QUICK_ENTRY_PARSER` names the class in use, so another
provider can be added later without changing the pages.
"""
from django.conf import settings
from django.utils.module_loading import import_string

from .base import Draft, EntryParser, ParseContext, ProjectName

__all__ = ["Draft", "EntryParser", "ParseContext", "ProjectName", "get_parser"]


def get_parser() -> EntryParser:
    return import_string(settings.QUICK_ENTRY_PARSER)()
