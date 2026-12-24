"""Puertos del dominio de Administrative Subdivisions."""

from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from gi_common_reference.subdivisions.domain.model import (
    AliasRecord,
    CatalogState,
    CountryCatalog,
    CoverageRecord,
    LocaleCatalog,
    NameRecord,
    Recoding,
    SubdivisionRecord,
)
from gi_common_reference.subdivisions.domain.policy import RequiredLocales, SelectionProfile
from gi_common_reference.subdivisions.domain.snapshot import HistoricalSnapshot


class SnapshotFormatError(ValueError):
    """El archivo no es un snapshot estructuralmente válido."""

    def __init__(self, errors: list[str]) -> None:
        super().__init__("; ".join(errors))
        self.errors = errors


SnapshotReader = Callable[[Path], dict[str, Any]]
PolicyLoader = Callable[[], RequiredLocales]
ProfileLoader = Callable[[], SelectionProfile]


class CatalogView(Protocol):
    def history(self) -> Sequence[HistoricalSnapshot]: ...

    def current_state(self) -> CatalogState: ...

    def locale_catalog(self) -> LocaleCatalog: ...

    def country_catalog(self) -> CountryCatalog: ...


class IncorporationTransaction(CatalogView, Protocol):
    def insert_snapshot(
        self,
        document: Mapping[str, Any],
        locale_snapshot_version: int,
        country_current_snapshot_version: int,
        policy_version: int,
        profile_version: int,
    ) -> None: ...

    def insert_subdivisions(
        self, subdivisions: Sequence[SubdivisionRecord], version: int
    ) -> None: ...

    def update_subdivisions(
        self, subdivisions: Sequence[SubdivisionRecord], version: int
    ) -> None: ...

    def record_recodings(self, recodings: Sequence[Recoding], version: int) -> None: ...

    def insert_names(self, names: Sequence[NameRecord]) -> None: ...

    def update_names(self, names: Sequence[NameRecord]) -> None: ...

    def insert_aliases(self, aliases: Sequence[AliasRecord]) -> None: ...

    def update_aliases(self, aliases: Sequence[AliasRecord]) -> None: ...

    def insert_coverage(self, coverage: Sequence[CoverageRecord], version: int) -> None: ...

    def refresh_search_index(self, subdivision_ids: Sequence[str]) -> None: ...

    def touch_subdivisions(self, subdivision_ids: Sequence[str], version: int) -> None: ...

    def check_constraints(self) -> None: ...


class SubdivisionRepository(Protocol):
    def transaction(self) -> AbstractContextManager[IncorporationTransaction]: ...

    def inspect(self) -> AbstractContextManager[CatalogView]: ...


class ReaderUnavailable(Exception):
    """La fuente de lectura no responde."""


@dataclass(frozen=True)
class SubdivisionView:
    record: SubdivisionRecord
    country_alpha2: str
    name: str | None
    name_locale_id: str | None
    name_locale_code: str | None
    name_is_fallback: bool


@dataclass(frozen=True)
class CoverageView:
    country_id: str
    status: str
    justification: str


@dataclass(frozen=True)
class QueryContext:
    """Versión vigente de Subdivisions y catálogo de Locale en una sola lectura."""

    snapshot_version: int | None
    locales: LocaleCatalog


class SubdivisionSession(Protocol):
    def snapshot_version(self) -> int | None: ...

    def locale_catalog(self) -> LocaleCatalog: ...

    def query_context(self) -> QueryContext: ...

    def country_exists(self, country_id: str) -> bool: ...

    def search_subdivisions(
        self,
        *,
        country_id: str | None,
        status: str | None,
        category: str | None,
        locale_ids: tuple[str, ...],
        search: str | None,
        limit: int,
        offset: int,
    ) -> tuple[Sequence[SubdivisionView], int]: ...

    def subdivision_by_id(
        self, subdivision_id: str, locale_ids: tuple[str, ...]
    ) -> SubdivisionView | None: ...

    def subdivision_by_code(
        self, iso_code: str, locale_ids: tuple[str, ...]
    ) -> SubdivisionView | None: ...

    def snapshot_exists(self, snapshot_version: int) -> bool: ...

    def coverage(
        self, country_id: str, snapshot_version: int | None = None
    ) -> CoverageView | None: ...


class SubdivisionReader(Protocol):
    def session(self) -> AbstractContextManager[SubdivisionSession]: ...
