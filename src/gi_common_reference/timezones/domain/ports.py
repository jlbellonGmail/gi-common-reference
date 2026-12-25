"""Puertos del dominio Time Zones: repositorio de incorporación, lector y motor temporal."""

from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from gi_common_reference.timezones.domain.model import (
    AliasRecord,
    CatalogState,
    CountryCatalog,
    CountryTimeZoneRecord,
    LocaleCatalog,
    LocalizationRecord,
    Publication,
    TimeZoneRecord,
)
from gi_common_reference.timezones.domain.snapshot import HistoricalSnapshot


class SnapshotFormatError(ValueError):
    """El archivo no es un snapshot estructuralmente válido; `errors` lista cada problema."""

    def __init__(self, errors: list[str]) -> None:
        super().__init__("; ".join(errors))
        self.errors = errors


SnapshotReader = Callable[[Path], dict[str, Any]]


class IncorporationTransaction(Protocol):
    def history(self) -> Sequence[HistoricalSnapshot]: ...

    def current_state(self) -> CatalogState: ...

    def locale_catalog(self) -> LocaleCatalog: ...

    def country_catalog(self) -> CountryCatalog: ...

    def insert_snapshot(
        self,
        document: Mapping[str, Any],
        locale_snapshot_version: int,
        country_snapshot_version: int,
    ) -> None: ...

    def insert_timezones(self, records: Sequence[TimeZoneRecord], version: int) -> None: ...

    def update_timezones(self, records: Sequence[TimeZoneRecord], version: int) -> None: ...

    def insert_aliases(self, aliases: Sequence[AliasRecord], version: int) -> None: ...

    def replace_associations(self, associations: Sequence[CountryTimeZoneRecord]) -> None: ...

    def replace_localizations(self, localizations: Sequence[LocalizationRecord]) -> None: ...

    def check_constraints(self) -> None: ...


class TimeZoneRepository(Protocol):
    def transaction(self) -> AbstractContextManager[IncorporationTransaction]: ...

    def inspect(self) -> AbstractContextManager["CatalogView"]: ...


class CatalogView(Protocol):
    def history(self) -> Sequence[HistoricalSnapshot]: ...

    def current_state(self) -> CatalogState: ...

    def locale_catalog(self) -> LocaleCatalog: ...

    def country_catalog(self) -> CountryCatalog: ...


class ReaderUnavailable(Exception):
    """La fuente de lectura no responde (p. ej. la base está caída)."""


@dataclass(frozen=True)
class TimeZoneView:
    """Una zona con sus alias, países y etiqueta en el locale pedido (con fallback IANA)."""

    record: TimeZoneRecord
    aliases: tuple[str, ...]
    country_ids: tuple[str, ...]
    label: str
    label_source: str | None
    label_fallback: bool
    search_terms: tuple[str, ...] = ()


@dataclass(frozen=True)
class SearchResult:
    items: tuple[TimeZoneView, ...]
    total: int


class TimeZoneSession(Protocol):
    def snapshot_version(self) -> int | None: ...

    def publication(self) -> Publication | None: ...

    def locale_exists(self, locale_id: str) -> bool: ...

    def country_exists(self, country_id: str) -> bool: ...

    def timezone_by_id(self, timezone_id: str, locale_id: str | None) -> TimeZoneView | None: ...

    def timezone_by_identifier(
        self, identifier: str, locale_id: str | None
    ) -> tuple[str, TimeZoneView] | None:
        """Devuelve (`canonical`|`alias`, vista). `identifier` normalizado por el dominio."""
        ...

    def timezones(
        self,
        *,
        query: str | None,
        country_id: str | None,
        locale_id: str | None,
        include_inactive: bool,
    ) -> Sequence[TimeZoneView]:
        """Zonas candidatas sin paginar; el caso de uso filtra, ordena y pagina."""
        ...


class TimeZoneReader(Protocol):
    def session(self) -> AbstractContextManager[TimeZoneSession]: ...


class ZoneRuntime(Protocol):
    """Motor temporal existente (stdlib `zoneinfo`): solo consulta disponibilidad y origen."""

    @property
    def engine(self) -> str: ...

    def tzdb_version(self, iana_names: Sequence[str] = ()) -> str | None:
        """Edición tzdb de la fuente usada para esas zonas, o None si no se puede determinar."""
        ...

    def available(self, iana_name: str) -> bool: ...
