"""Tipos del dominio de Administrative Subdivisions."""

from dataclasses import dataclass
from typing import Any

STATUSES = ("active", "inactive")
COVERAGE_STATUSES = ("pending", "complete", "not_applicable")
CATEGORIES = (
    "province",
    "state",
    "canton",
    "administrative_region",
    "federal_district",
    "territory",
    "autonomous_city",
    "autonomous_region",
    "region",
    "special_municipality",
    "prefecture",
)


@dataclass(frozen=True)
class Violation:
    rule: str
    message: str


@dataclass(frozen=True)
class SubdivisionRecord:
    subdivision_id: str
    country_id: str
    iso_code: str
    category: str
    status: str
    valid_from: str
    valid_to: str | None
    successor_subdivision_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class NameRecord:
    subdivision_id: str
    locale_id: str
    name: str


@dataclass(frozen=True)
class AliasRecord:
    subdivision_id: str
    locale_id: str
    alias: str


@dataclass(frozen=True)
class CoverageRecord:
    country_id: str
    status: str
    justification: str


@dataclass(frozen=True)
class Recoding:
    subdivision_id: str
    previous_code: str
    new_code: str
    provenance: Any


@dataclass(frozen=True)
class Reassignment:
    subdivision_id: str
    code: str
    provenance: Any


@dataclass(frozen=True)
class LocaleInfo:
    locale_id: str
    code: str
    status: str


@dataclass(frozen=True)
class LocaleCatalog:
    snapshot_version: int | None
    locales: tuple[LocaleInfo, ...] = ()


@dataclass(frozen=True)
class CountryInfo:
    country_id: str
    alpha2: str
    status: str


@dataclass(frozen=True)
class CountryCatalog:
    snapshot_version: int | None
    incorporated_versions: frozenset[int] = frozenset()
    countries: tuple[CountryInfo, ...] = ()


@dataclass(frozen=True)
class CatalogState:
    subdivisions: tuple[SubdivisionRecord, ...] = ()
    names: tuple[NameRecord, ...] = ()
    aliases: tuple[AliasRecord, ...] = ()
    coverage: tuple[CoverageRecord, ...] = ()
    historical_codes: tuple[tuple[str, str], ...] = ()
