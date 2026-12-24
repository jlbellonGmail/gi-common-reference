"""Incorporación de Time Zones contra Postgres real: flujo, rechazos, versiones y lector."""

import copy
from collections.abc import Callable
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import make_conninfo

from gi_common_reference.app import create_catalog_app
from gi_common_reference.bootstrap import (
    country_flag_store,
    postgres_country_reader,
    postgres_country_repository,
    postgres_reader,
    postgres_region_reader,
    postgres_region_repository,
    postgres_repository,
    postgres_time_zones_reader,
    postgres_time_zones_repository,
    read_time_zones_snapshot,
    required_locales,
    zone_runtime,
)
from gi_common_reference.countries.application.incorporate import (
    Outcome as CountryOutcome,
)
from gi_common_reference.countries.application.incorporate import (
    incorporate_snapshot as incorporate_countries,
)
from gi_common_reference.countries.domain.policy import (
    RequiredLocale,
)
from gi_common_reference.countries.domain.policy import (
    RequiredLocales as CountryPolicy,
)
from gi_common_reference.locales.application.incorporate import (
    Outcome as LocaleOutcome,
)
from gi_common_reference.locales.application.incorporate import (
    incorporate_snapshot as incorporate_locales,
)
from gi_common_reference.regions.application.incorporate import (
    incorporate_snapshot as incorporate_regions,
)
from gi_common_reference.timezones.application.incorporate import (
    Outcome,
    incorporate_snapshot,
)
from gi_common_reference.timezones.interfaces.cli import main
from tests.fixtures import countries as countries_fx
from tests.fixtures.regions import EN, ES, locale_snapshot
from tests.fixtures.timezones import (
    aliases_default,
    build_snapshot,
    localizations_default,
    timezone_id,
    timezones_default,
)

TABLES = (
    "timezone_snapshot",
    "timezone",
    "timezone_alias",
    "country_timezone",
    "timezone_locale",
)


def incorporate(url: str, document: dict[str, Any]) -> Any:
    return incorporate_snapshot(document, postgres_time_zones_repository(url))


def logical_state(url: str) -> dict[str, list[tuple[Any, ...]]]:
    with psycopg.connect(url) as conn:
        return {
            table: conn.execute(f"SELECT * FROM reference.{table}").fetchall() for table in TABLES
        }


def seeded(database_factory: Callable[[], str]) -> str:
    """Base con Locale, Regions y Countries sintéticos incorporados."""
    url = database_factory()
    placed = incorporate_locales(locale_snapshot(1), postgres_repository(url))
    assert placed.outcome is LocaleOutcome.INCORPORATED
    regions = incorporate_regions(
        countries_fx.regions_snapshot(1), postgres_region_repository(url), required_locales()
    )
    assert regions.outcome.value == "incorporated", regions.violations
    # Countries requiere assets de bandera: se usa el snapshot de 006/003 con excepciones.
    from tests.acceptance.cross_module_support import countries_snapshot

    policy = CountryPolicy(1, (RequiredLocale(EN, "en"), RequiredLocale(ES, "es")))
    document = countries_snapshot(1)
    result = incorporate_countries(
        document, postgres_country_repository(url), policy, country_flag_store()
    )
    assert result.outcome is CountryOutcome.INCORPORATED, result.violations
    return url


@pytest.fixture
def url(database_factory: Callable[[], str]) -> str:
    return seeded(database_factory)


def test_first_snapshot_round_trips_and_noop(url: str) -> None:
    document = build_snapshot(1)
    result = incorporate(url, document)
    assert result.outcome is Outcome.INCORPORATED, result.violations
    assert result.new_timezones == len(timezones_default())
    assert result.new_aliases == len(aliases_default())
    assert result.tzdb_version == "2025b"
    state = logical_state(url)
    assert len(state["timezone_snapshot"]) == 1
    assert len(state["timezone"]) == len(timezones_default())
    assert len(state["country_timezone"]) == 4
    assert len(state["timezone_locale"]) == len(localizations_default())
    snapshot = state["timezone_snapshot"][0]
    assert snapshot[4:6] == ("2025b", "tzdb-iana-v1")
    again = incorporate(url, document)
    assert again.outcome is Outcome.NOOP
    assert logical_state(url) == state


def test_published_example_cli_and_diff(url: str, tmp_path: Any) -> None:
    from tests.fixtures.timezones import EXAMPLE

    diff_code = main(
        ["diff", str(EXAMPLE)],
        environ={"REFERENCE_DATABASE_URL": url},
        repository_factory=postgres_time_zones_repository,
        snapshot_reader=read_time_zones_snapshot,
    )
    assert diff_code == 0
    assert logical_state(url)["timezone_snapshot"] == []
    code = main(
        ["incorporate", str(EXAMPLE)],
        environ={"REFERENCE_DATABASE_URL": url},
        repository_factory=postgres_time_zones_repository,
        snapshot_reader=read_time_zones_snapshot,
    )
    assert code == 0
    assert len(logical_state(url)["timezone"]) == 8


def test_rejections_are_atomic(url: str) -> None:
    first = incorporate(url, build_snapshot(1))
    assert first.outcome is Outcome.INCORPORATED
    before = logical_state(url)
    variants = []
    ghost_country = build_snapshot(
        2,
        country_timezones=[
            *build_snapshot(1)["country_timezones"],
            {
                "country_id": "00000000-0000-4000-8000-000000000000",
                "timezone_id": timezone_id("kol"),
                "source": "zone1970.tab",
            },
        ],
    )
    variants.append((ghost_country, "RF-7"))
    ghost_locale = build_snapshot(
        2,
        localizations=[
            *localizations_default(),
            {
                "timezone_id": timezone_id("kol"),
                "locale_id": "00000000-0000-4000-8000-000000000000",
                "label": "x",
                "search_terms": [],
                "source": "sintético",
            },
        ],
    )
    variants.append((ghost_locale, "RF-8"))
    omitted = build_snapshot(2, timezones=timezones_default()[:-1])
    variants.append((omitted, "RF-5"))
    for document, rule in variants:
        result = incorporate(url, document)
        assert result.outcome is Outcome.REJECTED
        assert rule in {v.rule for v in result.violations}
        assert logical_state(url) == before
    tampered = copy.deepcopy(build_snapshot(2))
    tampered["content_digest"] = "sha256:" + "0" * 64
    rejected = incorporate(url, tampered)
    assert rejected.outcome is Outcome.REJECTED and rejected.violations[0].rule == "RF-9"


def test_v2_preserves_identity_and_supports_rename_with_alias_and_retirement(url: str) -> None:
    assert incorporate(url, build_snapshot(1)).outcome is Outcome.INCORPORATED
    zones = timezones_default()
    zones[2]["iana_name"] = "America/Los_Angeles_New"
    zones[0]["status"] = "inactive"
    aliases = [
        *aliases_default(),
        {"alias": "America/Los_Angeles", "timezone_id": timezone_id("la")},
    ]
    associations = [
        a for a in build_snapshot(1)["country_timezones"] if a["timezone_id"] != timezone_id("ba")
    ]
    v2 = build_snapshot(
        2,
        timezones=zones,
        aliases=aliases,
        country_timezones=associations,
        tzdb={**build_snapshot(1)["tzdb"], "version": "2025c"},
    )
    result = incorporate(url, v2)
    assert result.outcome is Outcome.INCORPORATED, result.violations
    assert result.updated_timezones == 2
    reader = postgres_time_zones_reader(url)
    with reader.session() as session:
        resolved = session.timezone_by_identifier("America/Los_Angeles", None)
        assert resolved is not None
        match, view = resolved
        assert match == "alias"
        assert view.record.timezone_id == timezone_id("la")
        assert view.record.iana_name == "America/Los_Angeles_New"
        retired = session.timezone_by_id(timezone_id("ba"), None)
        assert retired is not None and retired.record.status == "inactive"


def test_http_contract_end_to_end_with_reader_role(url: str) -> None:
    assert incorporate(url, build_snapshot(1)).outcome is Outcome.INCORPORATED
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("ALTER ROLE reference_reader LOGIN PASSWORD 'reader-pw'")
    reader_url = make_conninfo(url, user="reference_reader", password="reader-pw")
    app = create_catalog_app(
        postgres_reader(reader_url),
        postgres_region_reader(reader_url),
        postgres_country_reader(reader_url),
        country_flag_store(),
        time_zones_reader=postgres_time_zones_reader(reader_url),
        time_zone_runtime=zone_runtime(),
    )
    client = TestClient(app)
    status = client.get("/v1/time-zones/version")
    assert status.status_code == 200
    payload = status.json()["data"]
    assert payload["catalog_snapshot_version"] == 1
    assert payload["tzdb_version"] == "2025b"
    assert payload["runtime"]["engine"] == "python-zoneinfo"
    assert payload["runtime"]["compatible"] is True
    search = client.get(
        "/v1/time-zones",
        params={
            "q": "nueva york",
            "country_id": countries_fx.country_id("US"),
            "locale_id": ES,
            "limit": 1,
        },
    )
    assert search.status_code == 200, search.text
    body = search.json()
    assert body["snapshot_version"] == 1
    assert body["data"]["total"] == 1 and body["data"]["items"][0]["label"] == "Hora del Este"
    alias = client.get("/v1/time-zones/resolve/US/Eastern")
    assert alias.status_code == 200, alias.text
    assert alias.json()["data"]["identifier"] == "US/Eastern"
    assert alias.json()["data"]["match"] == "alias"
    assert alias.json()["data"]["timezone"]["iana_name"] == "America/New_York"
    unknown = client.get("/v1/time-zones/resolve/Mars/Olympus")
    assert unknown.status_code == 404 and unknown.json()["error"]["code"] == "identifier_not_found"
    by_country = client.get(f"/v1/time-zones/by-country/{countries_fx.country_id('US')}")
    assert [z["iana_name"] for z in by_country.json()["data"]] == [
        "America/Los_Angeles",
        "America/New_York",
    ]
    assert client.post("/v1/time-zones", json={}).status_code == 405
    with psycopg.connect(reader_url) as reader_conn:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with reader_conn.transaction():
                reader_conn.execute("DELETE FROM reference.timezone")


def test_diff_of_v2_over_an_applied_catalog_shows_only_real_changes(
    url: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert incorporate(url, build_snapshot(1)).outcome is Outcome.INCORPORATED
    before = logical_state(url)

    def diff(document: dict[str, Any]) -> list[str]:
        capsys.readouterr()
        code = main(
            ["diff", "en-memoria.json"],
            environ={"REFERENCE_DATABASE_URL": url},
            repository_factory=postgres_time_zones_repository,
            snapshot_reader=lambda _: document,
        )
        assert code == 0
        return capsys.readouterr().out.splitlines()

    assert diff(build_snapshot(2)) == ["DIFF snapshot_version=2: 0 cambio(s)"]
    associations = build_snapshot(1)["country_timezones"]
    associations[0]["source"] = "zone.tab (sintético)"
    changed = build_snapshot(2, country_timezones=associations)
    assert diff(changed) == [
        "DIFF snapshot_version=2: 1 cambio(s)",
        f"  país-zona    cambio {countries_fx.country_id('AR')} / {timezone_id('ba')}: "
        "source zone1970.tab (sintético) -> zone.tab (sintético)",
    ]
    newer = build_snapshot(2, tzdb={**build_snapshot(1)["tzdb"], "version": "2025c"})
    assert diff(newer) == [
        "DIFF snapshot_version=2: 1 cambio(s)",
        "  tzdb         cambio versión 2025b -> 2025c",
    ]
    provenance = build_snapshot(1)["provenance"]
    provenance["sources"][0]["retrieved_at"] = "2026-12-24"
    assert diff(build_snapshot(2, provenance=provenance)) == [
        "DIFF snapshot_version=2: 1 cambio(s)",
        "  procedencia  cambio zones / tzdb sintético (zones): "
        "retrieved_at 2026-12-17 -> 2026-12-24",
    ]
    assert logical_state(url) == before


def run_diff(url: str, document: dict[str, Any]) -> int:
    return main(
        ["diff", "en-memoria.json"],
        environ={"REFERENCE_DATABASE_URL": url},
        repository_factory=postgres_time_zones_repository,
        snapshot_reader=lambda _: document,
    )


def test_an_unsupported_profile_is_rejected_by_incorporation_and_diff(
    url: str, capsys: pytest.CaptureFixture[str]
) -> None:
    before = logical_state(url)
    document = build_snapshot(1, tzdb={**build_snapshot(1)["tzdb"], "profile": "tzdb-iana-v2"})
    result = incorporate(url, document)
    assert result.outcome is Outcome.REJECTED
    assert [v.rule for v in result.violations] == ["RF-9"]
    assert logical_state(url) == before
    capsys.readouterr()
    assert run_diff(url, document) == 1
    assert "RF-9: tzdb.profile 'tzdb-iana-v2' no está soportado" in capsys.readouterr().err


def retire_country(url: str, key: str) -> None:
    """Incorpora Countries v2 con el país `key` en `inactive`."""
    from tests.acceptance.cross_module_support import countries_snapshot

    document = countries_snapshot(
        2,
        countries=[
            countries_fx.country(k, status="inactive" if k == key else "active")
            for k in countries_fx.DEFAULT_KEYS
        ],
    )
    policy = CountryPolicy(1, (RequiredLocale(EN, "en"), RequiredLocale(ES, "es")))
    result = incorporate_countries(
        document, postgres_country_repository(url), policy, country_flag_store()
    )
    assert result.outcome is CountryOutcome.INCORPORATED, result.violations


def test_new_association_with_an_inactive_country_is_rejected_atomically(
    url: str, capsys: pytest.CaptureFixture[str]
) -> None:
    retire_country(url, "CA")
    before = logical_state(url)
    result = incorporate(url, build_snapshot(1))
    assert result.outcome is Outcome.REJECTED
    assert [v.rule for v in result.violations] == ["RF-7"]
    assert "está inactive" in result.violations[0].message
    assert logical_state(url) == before
    capsys.readouterr()
    assert run_diff(url, build_snapshot(1)) == 1
    assert "está inactive" in capsys.readouterr().err


def test_published_association_is_kept_after_its_country_becomes_inactive(
    url: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert incorporate(url, build_snapshot(1)).outcome is Outcome.INCORPORATED
    published = logical_state(url)["country_timezone"]
    retire_country(url, "CA")
    v2 = build_snapshot(2, country_snapshot_version=2)
    capsys.readouterr()
    assert run_diff(url, v2) == 0
    assert "dependencia  cambio country_snapshot_version 1 -> 2" in capsys.readouterr().out
    result = incorporate(url, v2)
    assert result.outcome is Outcome.INCORPORATED, result.violations
    assert sorted(logical_state(url)["country_timezone"], key=str) == sorted(published, key=str)
    before = logical_state(url)
    extra = [
        *build_snapshot(1)["country_timezones"],
        {
            "country_id": countries_fx.country_id("CA"),
            "timezone_id": timezone_id("ny"),
            "source": "zone.tab (sintético)",
        },
    ]
    rejected = incorporate(
        url, build_snapshot(3, country_snapshot_version=2, country_timezones=extra)
    )
    assert rejected.outcome is Outcome.REJECTED
    assert [v.rule for v in rejected.violations] == ["RF-7"]
    assert logical_state(url) == before
