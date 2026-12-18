"""Consultas de solo lectura de Administrative Subdivisions."""

import re
from dataclasses import dataclass
from enum import StrEnum

from gi_common_reference.subdivisions.domain.codes import (
    is_valid_query_code,
    normalize_search,
)
from gi_common_reference.subdivisions.domain.model import (
    STATUSES,
    LocaleCatalog,
    LocaleInfo,
)
from gi_common_reference.subdivisions.domain.ports import (
    CoverageView,
    SubdivisionReader,
    SubdivisionView,
)

UUID_TEXT = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
)
STATUS_FILTERS = (*STATUSES, "all")
MAX_LIMIT = 100
DEFAULT_LIMIT = 20


class LookupStatus(StrEnum):
    FOUND = "found"
    NOT_FOUND = "not_found"
    INVALID = "invalid"


@dataclass(frozen=True)
class Lookup[T]:
    status: LookupStatus
    snapshot_version: int | None
    item: T | None = None
    error: str = ""
    detail: str = ""


@dataclass(frozen=True)
class Pagination:
    limit: int
    offset: int
    total: int

    @property
    def has_more(self) -> bool:
        return self.offset + self.limit < self.total


@dataclass(frozen=True)
class Listing:
    status: LookupStatus
    snapshot_version: int | None
    items: tuple[SubdivisionView, ...] = ()
    pagination: Pagination | None = None
    coverage: CoverageView | None = None
    error: str = ""
    detail: str = ""


@dataclass(frozen=True)
class _Invalid:
    error: str
    detail: str


def _build_locale_parts(
    by_id: dict[str, LocaleInfo], locale_id: str | None
) -> tuple[str | None, tuple[str, ...], _Invalid | None]:
    requested: str | None = None
    if locale_id is not None:
        if not UUID_TEXT.fullmatch(locale_id):
            return None, (), _Invalid("invalid_locale_id", "locale_id debe ser un UUID")
        requested = locale_id.lower()
        if requested not in by_id:
            return None, (), _Invalid("unknown_locale", "el locale_id no existe")
    ordered: list[str] = []
    if requested is not None:
        ordered.append(requested)
    for code in ("en", "es"):
        found = next(
            (
                item.locale_id
                for item in by_id.values()
                if item.code == code and item.status == "active"
            ),
            None,
        )
        if found is not None and found not in ordered:
            ordered.append(found)
    if requested is None and not ordered:
        ordered = [item.locale_id for item in by_id.values() if item.status == "active"]
    effective = requested if requested is not None else (ordered[0] if ordered else None)
    return effective, tuple(ordered), None


def _locale_ids(
    catalog: LocaleCatalog, locale_id: str | None
) -> tuple[str | None, tuple[str, ...], _Invalid | None]:
    return _build_locale_parts({item.locale_id: item for item in catalog.locales}, locale_id)


def _parse_non_negative(value: str | None, name: str, default: int) -> int | _Invalid:
    if value is None:
        return default
    if not isinstance(value, str) or not value.isdigit():
        return _Invalid(f"invalid_{name}", f"{name} debe ser un entero no negativo")
    return int(value)


def list_subdivisions(
    reader: SubdivisionReader,
    *,
    q: str | None = None,
    country_id: str | None = None,
    locale_id: str | None = None,
    status: str | None = None,
    category: str | None = None,
    limit: str | None = None,
    offset: str | None = None,
) -> Listing:
    chosen = "active" if status is None else status
    parsed_limit = _parse_non_negative(limit, "limit", DEFAULT_LIMIT)
    parsed_offset = _parse_non_negative(offset, "offset", 0)
    with reader.session() as session:
        context = session.query_context()
        catalog = context.locales
        version = context.snapshot_version
        problem: _Invalid | None = None
        if chosen not in STATUS_FILTERS:
            problem = _Invalid(
                "invalid_status", f"status debe ser uno de: {', '.join(STATUS_FILTERS)}"
            )
        elif country_id is not None and not UUID_TEXT.fullmatch(country_id):
            problem = _Invalid("invalid_country_id", "country_id debe ser un UUID")
        elif category is not None and not category.strip():
            problem = _Invalid("invalid_category", "category no puede ser vacía")
        if problem is None and isinstance(parsed_limit, _Invalid):
            problem = parsed_limit
        if problem is None and isinstance(parsed_offset, _Invalid):
            problem = parsed_offset
        if (
            problem is None
            and isinstance(parsed_limit, int)
            and not (1 <= parsed_limit <= MAX_LIMIT)
        ):
            problem = _Invalid("invalid_limit", f"limit debe estar entre 1 y {MAX_LIMIT}")
        locale = _locale_ids(catalog, locale_id) if problem is None else None
        if problem is None and locale is not None and locale[2] is not None:
            problem = locale[2]
        if problem is not None:
            return Listing(
                LookupStatus.INVALID, version, error=problem.error, detail=problem.detail
            )
        assert (
            locale is not None and isinstance(parsed_limit, int) and isinstance(parsed_offset, int)
        )
        search = normalize_search(q) if q is not None else ""
        search_value = search if search else None
        items, total = session.search_subdivisions(
            country_id=None if country_id is None else country_id.lower(),
            status=None if chosen == "all" else chosen,
            category=category,
            locale_ids=locale[1],
            search=search_value,
            limit=parsed_limit,
            offset=parsed_offset,
        )
        coverage = session.coverage(country_id.lower()) if country_id is not None else None
    return Listing(
        LookupStatus.FOUND,
        version,
        items=tuple(items),
        pagination=Pagination(parsed_limit, parsed_offset, total),
        coverage=coverage,
    )


def get_subdivision(
    reader: SubdivisionReader, subdivision_id: str, locale_id: str | None = None
) -> Lookup[SubdivisionView]:
    with reader.session() as session:
        version = session.snapshot_version()
        locale = _locale_ids(session.locale_catalog(), locale_id)
        if locale[2] is not None:
            return Lookup(LookupStatus.INVALID, version, None, locale[2].error, locale[2].detail)
        found = (
            session.subdivision_by_id(subdivision_id.lower(), locale[1])
            if UUID_TEXT.fullmatch(subdivision_id)
            else None
        )
    if found is None:
        return Lookup(
            LookupStatus.NOT_FOUND, version, None, "subdivision_not_found", "no encontrado"
        )
    return Lookup(LookupStatus.FOUND, version, found)


def resolve_subdivision(
    reader: SubdivisionReader, code: str | None, locale_id: str | None = None
) -> Lookup[SubdivisionView]:
    with reader.session() as session:
        version = session.snapshot_version()
        if code is None or not is_valid_query_code(code):
            return Lookup(
                LookupStatus.INVALID,
                version,
                None,
                "invalid_code",
                "el código debe tener formato ISO 3166-2 completo (p. ej. AR-B)",
            )
        locale = _locale_ids(session.locale_catalog(), locale_id)
        if locale[2] is not None:
            return Lookup(LookupStatus.INVALID, version, None, locale[2].error, locale[2].detail)
        found = session.subdivision_by_code(code.upper(), locale[1]) if code else None
    if found is None:
        return Lookup(
            LookupStatus.NOT_FOUND, version, None, "subdivision_not_found", "no encontrado"
        )
    return Lookup(LookupStatus.FOUND, version, found)


def get_coverage(
    reader: SubdivisionReader,
    country_id: str | None,
    snapshot_version: str | None = None,
) -> Lookup[CoverageView]:
    with reader.session() as session:
        current = session.snapshot_version()
        if country_id is None or not UUID_TEXT.fullmatch(country_id):
            return Lookup(
                LookupStatus.INVALID,
                current,
                None,
                "invalid_country_id",
                "country_id es obligatorio y debe ser un UUID",
            )
        requested: int | None = None
        if snapshot_version is not None:
            if not snapshot_version.isdigit() or int(snapshot_version) < 1:
                return Lookup(
                    LookupStatus.INVALID,
                    current,
                    None,
                    "invalid_snapshot_version",
                    "snapshot_version debe ser un entero positivo",
                )
            requested = int(snapshot_version)
            if not session.snapshot_exists(requested):
                return Lookup(
                    LookupStatus.NOT_FOUND,
                    current,
                    None,
                    "snapshot_version_not_found",
                    "la versión del snapshot no está incorporada",
                )
        version = requested if requested is not None else current
        key = country_id.lower()
        if not session.country_exists(key):
            return Lookup(
                LookupStatus.NOT_FOUND, version, None, "country_not_found", "no encontrado"
            )
        # `None` en `session.coverage` consulta la última versión; con `requested` la histórica.
        found = session.coverage(key, requested)
    if found is None:
        return Lookup(LookupStatus.NOT_FOUND, version, None, "coverage_not_found", "no encontrado")
    return Lookup(LookupStatus.FOUND, version, found)
