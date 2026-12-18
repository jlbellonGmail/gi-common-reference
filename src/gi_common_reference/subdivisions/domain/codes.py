"""Códigos ISO 3166-2 completos y normalización de búsqueda sin acentos."""

import re
import unicodedata
from datetime import date

ISO_CODE = re.compile(r"[A-Z]{2}-[A-Z0-9]{1,3}")
QUERY_CODE = re.compile(r"[A-Za-z]{2}-[A-Za-z0-9]{1,3}")
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
UUID_FORMAT = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def is_valid_iso_code(code: str) -> bool:
    return ISO_CODE.fullmatch(code) is not None


def is_valid_query_code(code: str) -> bool:
    return QUERY_CODE.fullmatch(code) is not None


def is_valid_uuid(value: str) -> bool:
    return UUID_FORMAT.fullmatch(value) is not None


def normalize_search(text: str) -> str:
    """Minúsculas, sin diacríticos ni controles y con espacios colapsados."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    stripped = "".join(
        char
        for char in decomposed
        if not unicodedata.combining(char) and unicodedata.category(char)[0] != "C"
    )
    return " ".join(stripped.split())


def is_valid_date(value: str) -> bool:
    if DATE.fullmatch(value) is None:
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True
