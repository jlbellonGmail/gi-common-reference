"""Tipos del dominio Time Zones.

La identidad estable es `timezone_id`. Los nombres IANA y los alias son claves de resolución,
no la identidad. No se persisten offset, reglas ni DST: eso pertenece al motor temporal.
"""

from dataclasses import dataclass
from typing import Any

STATUSES = ("active", "inactive")
KINDS = ("geographic", "fixed_offset")
# Único perfil de construcción tzdb que Reference admite (spec 010, D-1 y RF-9).
TZDB_PROFILE = "tzdb-iana-v1"


@dataclass(frozen=True)
class Violation:
    """Motivo de rechazo de un snapshot: `rule` es el requisito de la spec (p. ej. `RF-4`)."""

    rule: str
    message: str


@dataclass(frozen=True)
class TimeZoneRecord:
    timezone_id: str
    iana_name: str
    kind: str
    status: str


@dataclass(frozen=True)
class AliasRecord:
    alias: str
    timezone_id: str


@dataclass(frozen=True)
class CountryTimeZoneRecord:
    country_id: str
    timezone_id: str
    source: str


@dataclass(frozen=True)
class LocalizationRecord:
    timezone_id: str
    locale_id: str
    label: str
    search_terms: tuple[str, ...]
    source: str


@dataclass(frozen=True)
class TzdbFile:
    name: str
    sha256: str


@dataclass(frozen=True)
class TzdbInfo:
    version: str
    profile: str
    files: tuple[TzdbFile, ...]


@dataclass(frozen=True)
class ProvenanceSource:
    role: str
    name: str
    edition: str
    retrieved_at: str
    location: str
    checksum: str
    license: str


@dataclass(frozen=True)
class Provenance:
    sources: tuple[ProvenanceSource, ...]
    unresolved_conflicts: tuple[Any, ...]


@dataclass(frozen=True)
class IncomingCatalog:
    snapshot_version: int
    tzdb: TzdbInfo
    provenance: Provenance
    locale_snapshot_version: int
    country_snapshot_version: int
    timezones: tuple[TimeZoneRecord, ...]
    aliases: tuple[AliasRecord, ...]
    associations: tuple[CountryTimeZoneRecord, ...]
    localizations: tuple[LocalizationRecord, ...]


@dataclass(frozen=True)
class Publication:
    snapshot_version: int
    tzdb: TzdbInfo
    provenance: Provenance
    locale_snapshot_version: int
    country_snapshot_version: int


@dataclass(frozen=True)
class CatalogState:
    """Estado vigente del catálogo Time Zones."""

    timezones: tuple[TimeZoneRecord, ...] = ()
    aliases: tuple[AliasRecord, ...] = ()
    associations: tuple[CountryTimeZoneRecord, ...] = ()
    localizations: tuple[LocalizationRecord, ...] = ()
    publication: Publication | None = None  # metadatos publicados del último snapshot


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
    status: str


@dataclass(frozen=True)
class CountryCatalog:
    snapshot_version: int | None
    countries: tuple[CountryInfo, ...] = ()


Document = dict[str, Any]
