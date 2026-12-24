"""Consultas de solo lectura del catálogo Time Zones."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from gi_common_reference.timezones.domain.model import (
    ProvenanceSource,
    TimeZoneRecord,
    TzdbFile,
)
from gi_common_reference.timezones.domain.ports import (
    TimeZoneReader,
    TimeZoneView,
    ZoneRuntime,
)

UUID_TEXT = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
)
IDENTIFIER_TEXT = re.compile(r"^[A-Za-z0-9_+\-]+(/[A-Za-z0-9_+\-]+)*$")
DEFAULT_LIMIT = 50
MAX_LIMIT = 200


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
class Listing[T]:
    status: LookupStatus
    snapshot_version: int | None
    items: tuple[T, ...] = ()
    total: int = 0
    limit: int = 0
    offset: int = 0
    error: str = ""
    detail: str = ""


@dataclass(frozen=True)
class Resolution:
    identifier: str
    match: str  # canonical | alias
    timezone: TimeZoneView


@dataclass(frozen=True)
class PublicationMetadata:
    snapshot_version: int | None
    catalog_snapshot_version: int | None
    tzdb_version: str | None
    tzdb_profile: str | None
    tzdb_files: tuple[TzdbFile, ...]
    provenance_sources: tuple[ProvenanceSource, ...]
    locale_snapshot_version: int | None
    country_snapshot_version: int | None
    engine: str
    runtime_tzdb_version: str | None
    compatible: bool
    unavailable_zones: tuple[str, ...]


@dataclass(frozen=True)
class _Invalid:
    error: str
    detail: str


def normalize_text(value: str) -> str:
    """Minúsculas sin acentos ni marcas diacríticas, para búsqueda tolerante."""
    decomposed = unicodedata.normalize("NFKD", value)
    without_marks = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return without_marks.casefold()


def _locale(session: AnySession, locale_id: str | None) -> str | None | _Invalid:
    if locale_id is None:
        return None
    if not UUID_TEXT.fullmatch(locale_id):
        return _Invalid("invalid_locale_id", "locale_id debe ser un UUID")
    key = locale_id.lower()
    if not session.locale_exists(key):
        return _Invalid("unknown_locale", "el locale_id no existe en el catálogo de Locale")
    return key


class AnySession(Protocol):
    """Protocolo mínimo para las validaciones de sesión."""

    def locale_exists(self, locale_id: str) -> bool: ...

    def country_exists(self, country_id: str) -> bool: ...


def _matches(view: TimeZoneView, tokens: Sequence[str]) -> bool:
    fields = [
        view.record.iana_name,
        *view.aliases,
        view.label,
        *view.search_terms,
    ]
    haystack = " ".join(normalize_text(field) for field in fields)
    return all(token in haystack for token in tokens)


def get_publication(reader: TimeZoneReader, runtime: ZoneRuntime) -> PublicationMetadata:
    with reader.session() as session:
        publication = session.publication()
        views = session.timezones(
            query=None,
            country_id=None,
            locale_id=None,
            include_inactive=False,
        )
    unavailable = tuple(
        sorted(
            view.record.iana_name for view in views if not runtime.available(view.record.iana_name)
        )
    )
    runtime_tzdb_version = runtime.tzdb_version([view.record.iana_name for view in views])
    if publication is None:
        return PublicationMetadata(
            snapshot_version=None,
            catalog_snapshot_version=None,
            tzdb_version=None,
            tzdb_profile=None,
            tzdb_files=(),
            provenance_sources=(),
            locale_snapshot_version=None,
            country_snapshot_version=None,
            engine=runtime.engine,
            runtime_tzdb_version=runtime_tzdb_version,
            compatible=not unavailable,
            unavailable_zones=unavailable,
        )
    return PublicationMetadata(
        snapshot_version=publication.snapshot_version,
        catalog_snapshot_version=publication.snapshot_version,
        tzdb_version=publication.tzdb.version,
        tzdb_profile=publication.tzdb.profile,
        tzdb_files=publication.tzdb.files,
        provenance_sources=publication.provenance.sources,
        locale_snapshot_version=publication.locale_snapshot_version,
        country_snapshot_version=publication.country_snapshot_version,
        engine=runtime.engine,
        runtime_tzdb_version=runtime_tzdb_version,
        compatible=not unavailable,
        unavailable_zones=unavailable,
    )


def get_timezone_by_id(
    reader: TimeZoneReader, timezone_id: str, locale_id: str | None = None
) -> Lookup[TimeZoneView]:
    with reader.session() as session:
        version = session.snapshot_version()
        if not UUID_TEXT.fullmatch(timezone_id):
            return Lookup(
                LookupStatus.INVALID,
                version,
                None,
                "invalid_timezone_id",
                "timezone_id debe ser un UUID",
            )
        locale = _locale(session, locale_id)
        if isinstance(locale, _Invalid):
            return Lookup(LookupStatus.INVALID, version, None, locale.error, locale.detail)
        found = session.timezone_by_id(
            timezone_id.lower(), locale if isinstance(locale, str) else None
        )
    if found is None:
        return Lookup(LookupStatus.NOT_FOUND, version, None, "timezone_not_found", "no encontrado")
    return Lookup(LookupStatus.FOUND, version, found)


def resolve_identifier(
    reader: TimeZoneReader, identifier: str, locale_id: str | None = None
) -> Lookup[Resolution]:
    with reader.session() as session:
        version = session.snapshot_version()
        if not IDENTIFIER_TEXT.fullmatch(identifier):
            return Lookup(
                LookupStatus.INVALID,
                version,
                None,
                "invalid_identifier",
                "el identificador debe ser un nombre IANA o alias sin espacios",
            )
        locale = _locale(session, locale_id)
        if isinstance(locale, _Invalid):
            return Lookup(LookupStatus.INVALID, version, None, locale.error, locale.detail)
        found = session.timezone_by_identifier(
            identifier, locale if isinstance(locale, str) else None
        )
    if found is None:
        return Lookup(
            LookupStatus.NOT_FOUND,
            version,
            None,
            "identifier_not_found",
            "identificador desconocido",
        )
    match, view = found
    return Lookup(LookupStatus.FOUND, version, Resolution(identifier, match, view))


def list_timezones(
    reader: TimeZoneReader,
    *,
    q: str | None = None,
    country_id: str | None = None,
    locale_id: str | None = None,
    include_inactive: bool = False,
    limit: int = DEFAULT_LIMIT,
    offset: int = 0,
) -> Listing[TimeZoneView]:
    with reader.session() as session:
        version = session.snapshot_version()
        if limit < 1 or limit > MAX_LIMIT:
            return Listing(
                LookupStatus.INVALID,
                version,
                error="invalid_limit",
                detail=f"limit debe estar entre 1 y {MAX_LIMIT}",
            )
        if offset < 0:
            return Listing(
                LookupStatus.INVALID, version, error="invalid_offset", detail="offset debe ser >= 0"
            )
        if q is not None and not q.strip():
            return Listing(
                LookupStatus.INVALID,
                version,
                error="invalid_query",
                detail="q no puede estar vacío",
            )
        locale = _locale(session, locale_id)
        if isinstance(locale, _Invalid):
            return Listing(LookupStatus.INVALID, version, error=locale.error, detail=locale.detail)
        key_country: str | None = None
        if country_id is not None:
            if not UUID_TEXT.fullmatch(country_id):
                return Listing(
                    LookupStatus.INVALID,
                    version,
                    error="invalid_country_id",
                    detail="country_id debe ser un UUID",
                )
            key_country = country_id.lower()
            if not session.country_exists(key_country):
                return Listing(
                    LookupStatus.NOT_FOUND,
                    version,
                    error="country_not_found",
                    detail="no encontrado",
                )
        items = session.timezones(
            query=None,
            country_id=key_country,
            locale_id=locale if isinstance(locale, str) else None,
            include_inactive=include_inactive,
        )
    chosen: list[TimeZoneView] = list(items)
    if q is not None:
        tokens = [normalize_text(token) for token in q.split() if token.strip()]
        chosen = [item for item in chosen if _matches(item, tokens)]
    chosen.sort(key=lambda v: (v.record.iana_name.encode("utf-8"), v.record.timezone_id))
    total = len(chosen)
    page = tuple(chosen[offset : offset + limit])
    return Listing(LookupStatus.FOUND, version, page, total, limit, offset)


def list_timezones_by_country(
    reader: TimeZoneReader,
    country_id: str,
    locale_id: str | None = None,
    include_inactive: bool = False,
) -> Listing[TimeZoneView]:
    with reader.session() as session:
        version = session.snapshot_version()
        if not UUID_TEXT.fullmatch(country_id):
            return Listing(
                LookupStatus.INVALID,
                version,
                error="invalid_country_id",
                detail="country_id debe ser un UUID",
            )
        locale = _locale(session, locale_id)
        if isinstance(locale, _Invalid):
            return Listing(LookupStatus.INVALID, version, error=locale.error, detail=locale.detail)
        key = country_id.lower()
        if not session.country_exists(key):
            return Listing(
                LookupStatus.NOT_FOUND,
                version,
                error="country_not_found",
                detail="no encontrado",
            )
        items = session.timezones(
            query=None,
            country_id=key,
            locale_id=locale if isinstance(locale, str) else None,
            include_inactive=include_inactive,
        )
    chosen = sorted(items, key=lambda v: (v.record.iana_name.encode("utf-8"), v.record.timezone_id))
    return Listing(LookupStatus.FOUND, version, tuple(chosen), len(chosen))


def record_dict(record: TimeZoneRecord) -> dict[str, str]:
    return {
        "timezone_id": record.timezone_id,
        "iana_name": record.iana_name,
        "kind": record.kind,
        "status": record.status,
    }
