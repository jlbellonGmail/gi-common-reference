"""`diff` de un snapshot v2 contra un catálogo v1 no vacío (RF-11): solo lo que cambia."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from typing import Any, cast

from gi_common_reference.timezones.application.diff import preview_snapshot
from gi_common_reference.timezones.application.incorporate import Outcome
from gi_common_reference.timezones.domain.catalog import incoming_from
from gi_common_reference.timezones.domain.model import (
    CatalogState,
    CountryCatalog,
    LocaleCatalog,
    Publication,
)
from gi_common_reference.timezones.domain.ports import TimeZoneRepository
from gi_common_reference.timezones.domain.snapshot import HistoricalSnapshot
from tests.fixtures.countries import country_id
from tests.fixtures.regions import EN, ES
from tests.fixtures.timezones import (
    alias_hash,
    associations_default,
    build_snapshot,
    localizations_default,
    provenance_default,
    timezone_id,
    tzdb_default,
)
from tests.unit.timezones.test_catalog import countries, locales


class AppliedCatalog:
    """Vista de solo lectura con un snapshot ya incorporado."""

    def __init__(
        self, document: dict[str, Any], *, locale_version: int = 1, country_version: int = 1
    ) -> None:
        self.document = document
        self.locale_version, self.country_version = locale_version, country_version

    @contextmanager
    def inspect(self) -> Iterator["AppliedCatalog"]:
        yield self

    def history(self) -> list[HistoricalSnapshot]:
        return [HistoricalSnapshot(1, self.document["content_digest"])]

    def current_state(self) -> CatalogState:
        applied = incoming_from(self.document)
        return CatalogState(
            applied.timezones,
            applied.aliases,
            applied.associations,
            applied.localizations,
            Publication(1, applied.tzdb, applied.provenance, 1, 1),
        )

    def locale_catalog(self) -> LocaleCatalog:
        return replace(locales(), snapshot_version=self.locale_version)

    def country_catalog(self) -> CountryCatalog:
        return replace(countries(), snapshot_version=self.country_version)


class EmptyCatalog(AppliedCatalog):
    """Todavía no se incorporó ningún snapshot."""

    def history(self) -> list[HistoricalSnapshot]:
        return []

    def current_state(self) -> CatalogState:
        return CatalogState()


def diff_from_v1(**changes: Any) -> tuple[str, ...]:
    repository = cast(TimeZoneRepository, AppliedCatalog(build_snapshot(1)))
    result = preview_snapshot(build_snapshot(2, **changes), repository)
    assert result.outcome is Outcome.INCORPORATED, result.violations
    return result.lines


def test_an_unchanged_catalog_has_an_empty_diff() -> None:
    assert diff_from_v1() == ()


def test_a_source_only_change_in_an_association_is_shown() -> None:
    associations = associations_default()
    associations[0]["source"] = "zone.tab (sintético)"
    assert diff_from_v1(country_timezones=associations) == (
        f"país-zona    cambio {country_id('AR')} / {timezone_id('ba')}: "
        "source zone1970.tab (sintético) -> zone.tab (sintético)",
    )


def test_a_localization_change_names_the_changed_fields() -> None:
    localizations = localizations_default()
    localizations[0]["source"] = "otra fuente"
    localizations[1]["search_terms"] = ["Nueva York"]
    assert set(diff_from_v1(localizations=localizations)) == {
        f"localización cambio {timezone_id('ny')} / {EN}: "
        "source sintético (no CLDR) -> otra fuente",
        f"localización cambio {timezone_id('ny')} / {ES}: "
        "términos ['Nueva York', 'Estados Unidos'] -> ['Nueva York']",
    }


def test_the_tzdb_line_appears_only_when_tzdb_changes() -> None:
    assert diff_from_v1(tzdb={**tzdb_default(), "version": "2025c"}) == (
        "tzdb         cambio versión 2025b -> 2025c",
    )
    files = tzdb_default()["files"]
    files[0]["sha256"] = alias_hash("otro contenido")
    assert diff_from_v1(tzdb={**tzdb_default(), "files": files}) == (
        "tzdb         cambio archivos zone1970.tab",
    )
    assert diff_from_v1(tzdb={**tzdb_default(), "files": files[::-1]}) == (
        "tzdb         cambio archivos zone1970.tab",
    )


def test_a_change_of_a_provenance_source_names_the_changed_fields() -> None:
    provenance = provenance_default()
    provenance["sources"][0] |= {"edition": "2025c", "license": "otra licencia"}
    assert diff_from_v1(provenance=provenance) == (
        "procedencia  cambio zones / tzdb sintético (zones): edition 2025b -> 2025c, "
        "license dominio público (ejemplo sintético) -> otra licencia",
    )


def test_added_and_removed_provenance_sources_are_shown() -> None:
    provenance = provenance_default()
    provenance["sources"][0]["name"] = "otra fuente"
    lines = diff_from_v1(provenance=provenance)
    assert [line.split(": ", 1)[0] for line in lines] == [
        "procedencia  alta zones / otra fuente",
        "procedencia  baja zones / tzdb sintético (zones)",
    ]
    assert all("edition 2025b, retrieved_at 2026-12-17" in line for line in lines)


def test_reordering_provenance_sources_is_not_a_change() -> None:
    provenance = provenance_default()
    provenance["sources"].reverse()
    assert diff_from_v1(provenance=provenance) == ()


def test_a_change_of_dependency_versions_is_shown() -> None:
    """Se publican las versiones vigentes de Locale y Countries al incorporar."""
    applied = AppliedCatalog(build_snapshot(1), locale_version=3, country_version=2)
    result = preview_snapshot(build_snapshot(2), cast(TimeZoneRepository, applied))
    assert result.lines == (
        "dependencia  cambio locale_snapshot_version 1 -> 3",
        "dependencia  cambio country_snapshot_version 1 -> 2",
    )


def test_the_first_diff_shows_the_publication_metadata_as_new() -> None:
    empty = EmptyCatalog(build_snapshot(1))
    result = preview_snapshot(build_snapshot(1), cast(TimeZoneRepository, empty))
    assert result.outcome is Outcome.INCORPORATED, result.violations
    assert "dependencia  alta locale_snapshot_version 1" in result.lines
    assert "dependencia  alta country_snapshot_version 1" in result.lines
    assert sum(line.startswith("procedencia  alta ") for line in result.lines) == 4
