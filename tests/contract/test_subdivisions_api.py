"""Contrato público `/v1/subdivisions` con Postgres real y datos sintéticos (spec 009)."""

import json
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest
from alembic import command
from fastapi.testclient import TestClient
from psycopg.conninfo import make_conninfo

from gi_common_reference.app import (
    app_from_environment,
    belongs_to_subdivisions,
    create_catalog_app,
    subdivisions_openapi_document,
)
from gi_common_reference.bootstrap import (
    postgres_country_reader,
    postgres_country_repository,
    postgres_reader,
    postgres_region_reader,
    postgres_region_repository,
    postgres_repository,
    postgres_subdivision_reader,
    postgres_subdivision_repository,
    required_locales,
    subdivision_required_locales,
    subdivision_selection_profile,
)
from gi_common_reference.countries.application.incorporate import (
    Outcome as CountryOutcome,
)
from gi_common_reference.countries.application.incorporate import (
    incorporate_snapshot as incorporate_countries,
)
from gi_common_reference.countries.infrastructure.flag_store import DirectoryFlagStore
from gi_common_reference.locales.application.incorporate import (
    incorporate_snapshot as incorporate_locales,
)
from gi_common_reference.regions.application.incorporate import (
    incorporate_snapshot as incorporate_regions,
)
from gi_common_reference.subdivisions.application.incorporate import (
    Outcome,
    incorporate_snapshot,
)
from gi_common_reference.subdivisions.interfaces.http import (
    create_api as create_subdivisions_api,
)
from tests.conftest import alembic_config, with_database
from tests.fixtures import countries as countries_fx
from tests.fixtures import subdivisions as fx
from tests.fixtures.countries import FLAGS_DIR, regions_snapshot
from tests.fixtures.countries import POLICY as COUNTRY_POLICY
from tests.fixtures.regions import EN, ES, FR, locale_snapshot

ROOT = Path(__file__).resolve().parents[2]
CONTRACT = ROOT / "contracts" / "subdivisions-api.v1.openapi.json"
READER_URL = "REFERENCE_READER_DATABASE_URL"


@pytest.fixture(scope="module")
def reader_url(postgres_with_roles: str) -> Iterator[str]:
    name = f"subd_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(postgres_with_roles, autocommit=True) as admin:
        admin.execute(f'CREATE DATABASE "{name}"')
    url = with_database(postgres_with_roles, name)
    command.upgrade(alembic_config(url), "head")
    incorporate_locales(locale_snapshot(1), postgres_repository(url))
    incorporate_regions(regions_snapshot(1), postgres_region_repository(url), required_locales())
    store = DirectoryFlagStore(FLAGS_DIR)
    countries_result = incorporate_countries(
        countries_fx.build_snapshot(1), postgres_country_repository(url), COUNTRY_POLICY, store
    )
    assert countries_result.outcome is CountryOutcome.INCORPORATED, countries_result.violations
    policy = subdivision_required_locales()
    profile = subdivision_selection_profile()
    for document in (fx.snapshot_v1(), fx.snapshot_v2()):
        result = incorporate_snapshot(
            document, postgres_subdivision_repository(url), policy, profile
        )
        assert result.outcome is Outcome.INCORPORATED, result.violations
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("ALTER ROLE reference_reader LOGIN PASSWORD 'reader-pw'")
    yield make_conninfo(url, user="reference_reader", password="reader-pw")
    with psycopg.connect(postgres_with_roles, autocommit=True) as admin:
        admin.execute(f'DROP DATABASE "{name}" WITH (FORCE)')


def client_for(url: str) -> TestClient:
    return TestClient(
        create_catalog_app(
            postgres_reader(url),
            postgres_region_reader(url),
            postgres_country_reader(url),
            DirectoryFlagStore(FLAGS_DIR),
            subdivisions_reader=postgres_subdivision_reader(url),
        )
    )


@pytest.fixture
def api(reader_url: str) -> TestClient:
    return client_for(reader_url)


def active_codes(response: Any) -> list[str]:
    return [item["iso_code"] for item in response.json()["data"]]


def test_default_list_is_active_and_deterministic_with_pagination(api: TestClient) -> None:
    response = api.get("/v1/subdivisions", params={"locale_id": EN})
    assert response.status_code == 200
    body = response.json()
    assert body["snapshot_version"] == 2
    assert body["coverage"] is None
    assert body["pagination"] == {"limit": 20, "offset": 0, "total": 14, "has_more": False}
    assert active_codes(response) == [
        "AR-B",
        "AR-C",
        "AR-SF",
        "CA-ON",
        "CA-QC",
        "CA-SJ",
        "CA-YT",
        "NA-KH",
        "TW-TPE",
        "US-CA",
        "US-DC",
        "US-NY",
        "US-TX",
        "US-WA",
    ]
    page = api.get("/v1/subdivisions", params={"limit": "3", "offset": "3", "locale_id": EN})
    assert active_codes(page) == ["CA-ON", "CA-QC", "CA-SJ"]
    assert page.json()["pagination"] == {"limit": 3, "offset": 3, "total": 14, "has_more": True}
    beyond = api.get("/v1/subdivisions", params={"limit": "3", "offset": "100"})
    assert beyond.status_code == 200
    assert beyond.json()["data"] == []
    assert beyond.json()["pagination"] == {
        "limit": 3,
        "offset": 100,
        "total": 14,
        "has_more": False,
    }


def test_inactive_are_excluded_by_default_and_queryable(api: TestClient) -> None:
    all_items = api.get("/v1/subdivisions", params={"status": "all", "locale_id": EN}).json()
    assert len(all_items["data"]) == 15
    retired = api.get("/v1/subdivisions", params={"status": "inactive"}).json()["data"]
    assert [(item["iso_code"], item["status"], item["valid_to"]) for item in retired] == [
        ("AR-J", "inactive", "2026-01-01")
    ]
    by_id = api.get(f"/v1/subdivisions/{fx.subdivision_id('ar-j')}")
    assert by_id.status_code == 200
    assert by_id.json()["data"]["status"] == "inactive"
    assert by_id.json()["data"]["successor_subdivision_ids"] == [fx.subdivision_id("ar-sf")]


def test_search_by_name_code_and_alias_is_accent_and_case_insensitive(api: TestClient) -> None:
    by_accent = api.get("/v1/subdivisions", params={"q": "córdoba", "locale_id": ES})
    assert [item["iso_code"] for item in by_accent.json()["data"]] == ["AR-C"]
    assert by_accent.json()["data"][0]["name"] == "Córdoba (provincia)"
    by_plain = api.get("/v1/subdivisions", params={"q": "cordoba", "locale_id": EN})
    assert [item["iso_code"] for item in by_plain.json()["data"]] == ["AR-C"]
    assert by_plain.json()["data"][0]["name"] == "Córdoba"
    by_code = api.get("/v1/subdivisions", params={"q": "ar-b", "locale_id": EN})
    assert [item["iso_code"] for item in by_code.json()["data"]] == ["AR-B"]
    by_alias = api.get("/v1/subdivisions", params={"q": "PBA", "locale_id": EN})
    assert [item["iso_code"] for item in by_alias.json()["data"]] == ["AR-B"]
    assert by_alias.json()["data"][0]["iso_code"] == "AR-B"
    for wildcard in ("%", "_"):
        literal = api.get("/v1/subdivisions", params={"q": wildcard, "locale_id": EN})
        assert literal.status_code == 200 and literal.json()["data"] == []


def test_world_search_homonyms_return_country_to_distinguish(api: TestClient) -> None:
    world = api.get(
        "/v1/subdivisions",
        params={"q": "san juan", "status": "all", "locale_id": EN},
    )
    assert world.status_code == 200
    found = {item["iso_code"]: item["country_alpha2"] for item in world.json()["data"]}
    assert found == {"AR-J": "AR", "CA-SJ": "CA"}


def test_filter_by_country_includes_coverage_and_differentiates_states(api: TestClient) -> None:
    ar = api.get(
        "/v1/subdivisions",
        params={"country_id": countries_fx.country_id("AR"), "locale_id": ES},
    )
    assert ar.status_code == 200
    assert ar.json()["coverage"] == {
        "country_id": countries_fx.country_id("AR"),
        "status": "complete",
        "justification": "Cobertura sintética completa para el perfil v1",
    }
    assert active_codes(ar) == ["AR-B", "AR-C", "AR-SF"]
    pr = api.get(
        "/v1/subdivisions",
        params={"country_id": countries_fx.country_id("PR"), "locale_id": EN},
    )
    assert pr.json()["data"] == []
    assert pr.json()["coverage"]["status"] == "pending"
    aq = api.get(
        "/v1/subdivisions",
        params={"country_id": countries_fx.country_id("AQ"), "locale_id": EN},
    )
    assert aq.json()["data"] == []
    assert aq.json()["coverage"]["status"] == "not_applicable"
    assert aq.json()["coverage"]["justification"]
    missing = api.get("/v1/subdivisions", params={"q": "no-existe-xyz"})
    assert missing.status_code == 200 and missing.json()["data"] == []


def test_coverage_endpoint(api: TestClient) -> None:
    for key, code in (("PR", "pending"), ("AR", "complete"), ("AQ", "not_applicable")):
        response = api.get(
            "/v1/subdivisions/coverage",
            params={"country_id": countries_fx.country_id(key)},
        )
        assert response.status_code == 200
        assert response.json()["data"]["status"] == code
        assert response.json()["data"]["justification"]
    missing = api.get("/v1/subdivisions/coverage")
    assert missing.status_code == 422
    assert missing.json()["error"]["code"] == "invalid_country_id"
    ghost = api.get("/v1/subdivisions/coverage", params={"country_id": str(uuid.uuid4())})
    assert ghost.status_code == 404 and ghost.json()["error"]["code"] == "country_not_found"
    historical = api.get(
        "/v1/subdivisions/coverage",
        params={"country_id": countries_fx.country_id("AR"), "snapshot_version": "1"},
    )
    assert historical.status_code == 200
    assert historical.json()["snapshot_version"] == 1
    assert historical.json()["data"]["status"] == "complete"
    unknown_version = api.get(
        "/v1/subdivisions/coverage",
        params={"country_id": countries_fx.country_id("AR"), "snapshot_version": "99"},
    )
    assert unknown_version.status_code == 404
    assert unknown_version.json()["error"]["code"] == "snapshot_version_not_found"
    bad_version = api.get(
        "/v1/subdivisions/coverage",
        params={"country_id": countries_fx.country_id("AR"), "snapshot_version": "x"},
    )
    assert bad_version.status_code == 422
    assert bad_version.json()["error"]["code"] == "invalid_snapshot_version"


def test_fallback_reports_effective_locale(api: TestClient) -> None:
    french = api.get(f"/v1/subdivisions/{fx.subdivision_id('ar-c')}", params={"locale_id": FR})
    assert french.status_code == 200
    data = french.json()["data"]
    assert data["name"] == "Córdoba"
    assert data["name_locale_id"] == EN
    assert data["name_locale_code"] == "en"
    assert data["name_is_fallback"] is True
    spanish = api.get(
        f"/v1/subdivisions/{fx.subdivision_id('ar-c')}", params={"locale_id": ES}
    ).json()["data"]
    assert spanish["name"] == "Córdoba (provincia)"
    assert spanish["name_is_fallback"] is False
    default = api.get(f"/v1/subdivisions/{fx.subdivision_id('ar-c')}").json()["data"]
    assert default["name_locale_code"] == "en" and default["name_is_fallback"] is False


def test_resolve_by_code_is_case_insensitive_and_lists_retired(api: TestClient) -> None:
    active = api.get("/v1/subdivisions/resolve", params={"code": "ar-b", "locale_id": EN})
    assert active.status_code == 200
    assert active.json()["data"]["subdivision_id"] == fx.subdivision_id("ar-b")
    retired = api.get("/v1/subdivisions/resolve", params={"code": "AR-J"})
    assert retired.status_code == 200
    assert retired.json()["data"]["status"] == "inactive"
    unknown = api.get("/v1/subdivisions/resolve", params={"code": "ZZ-Z"})
    assert unknown.status_code == 404
    assert unknown.json()["error"]["code"] == "subdivision_not_found"
    bad = api.get("/v1/subdivisions/resolve", params={"code": "ARB"})
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "invalid_code"
    missing_code = api.get("/v1/subdivisions/resolve")
    assert missing_code.status_code == 422
    assert missing_code.json() == {
        "snapshot_version": 2,
        "error": {"code": "invalid_code", "message": missing_code.json()["error"]["message"]},
    }


def test_invalid_parameters_and_not_found_are_different(api: TestClient) -> None:
    cases = [
        ("/v1/subdivisions", {"status": "deprecated"}, "invalid_status"),
        ("/v1/subdivisions", {"country_id": "ar"}, "invalid_country_id"),
        ("/v1/subdivisions", {"locale_id": "es"}, "invalid_locale_id"),
        ("/v1/subdivisions", {"locale_id": str(uuid.uuid4())}, "unknown_locale"),
        ("/v1/subdivisions", {"limit": "0"}, "invalid_limit"),
        ("/v1/subdivisions", {"limit": "101"}, "invalid_limit"),
        ("/v1/subdivisions", {"limit": "x"}, "invalid_limit"),
        ("/v1/subdivisions", {"offset": "-1"}, "invalid_offset"),
        (f"/v1/subdivisions/{uuid.uuid4()}", {}, "subdivision_not_found"),
        ("/v1/subdivisions/not-a-uuid", {}, "subdivision_not_found"),
    ]
    for path, params, code in cases:
        response = api.get(path, params=params)
        expected = 404 if code == "subdivision_not_found" else 422
        assert response.status_code == expected, (path, params, response.text)
        assert response.json()["error"]["code"] == code
        assert response.json()["snapshot_version"] == 2


def test_read_only_and_contract_composition(api: TestClient) -> None:
    for method in ("post", "put", "patch", "delete"):
        response = getattr(api, method)("/v1/subdivisions")
        assert response.status_code == 405
        assert response.json()["error"]["code"] == "method_not_allowed"
        assert (
            getattr(api, method)(f"/v1/subdivisions/{fx.subdivision_id('ar-b')}").status_code == 405
        )
    published = json.loads(CONTRACT.read_text(encoding="utf-8"))
    assert subdivisions_openapi_document() == published
    assert api.get("/v1/openapi/subdivisions.json").json() == published
    assert api.get("/v1/countries/by-alpha2/AR").status_code == 200
    assert api.get(f"/v1/subdivisions/{fx.subdivision_id('ar-b')}").status_code == 200
    for path in ("/v1/subdivisions", "/v1/subdivisions/x", "/v1/openapi/subdivisions.json"):
        assert belongs_to_subdivisions(path)
    assert not belongs_to_subdivisions("/v1/countries")
    assert not belongs_to_subdivisions("/v1/subdivisionsx")


def test_empty_catalog_and_app_from_environment(reader_url: str, database_factory: Any) -> None:
    client = TestClient(app_from_environment({READER_URL: reader_url}))
    assert client.get("/v1/subdivisions").status_code == 200
    assert client.get(f"/v1/subdivisions/{fx.subdivision_id('ar-b')}").status_code == 200
    empty_url = database_factory()
    empty = TestClient(create_subdivisions_api(postgres_subdivision_reader(empty_url)))
    listed = empty.get("/v1/subdivisions")
    assert listed.status_code == 200
    assert listed.json() == {
        "snapshot_version": None,
        "data": [],
        "pagination": {"limit": 20, "offset": 0, "total": 0, "has_more": False},
        "coverage": None,
    }
    for path in (
        f"/v1/subdivisions/{fx.subdivision_id('ar-b')}",
        "/v1/subdivisions/resolve?code=AR-B",
        f"/v1/subdivisions/coverage?country_id={countries_fx.country_id('AR')}",
    ):
        response = empty.get(path)
        assert response.status_code == 404 and response.json()["snapshot_version"] is None


def test_openapi_declares_only_get_and_stable_surface() -> None:
    document = subdivisions_openapi_document()
    assert set(document["paths"]) == {
        "/v1/subdivisions",
        "/v1/subdivisions/{subdivision_id}",
        "/v1/subdivisions/resolve",
        "/v1/subdivisions/coverage",
    }
    for operations in document["paths"].values():
        assert set(operations) == {"get"}
        assert "200" in operations["get"]["responses"]
    schemas = document["components"]["schemas"]
    assert "HTTPValidationError" not in schemas
    assert "subdivision_id" in schemas["Subdivision"]["properties"]
    assert "country_id" in schemas["Subdivision"]["properties"]
    text = json.dumps(document)
    for forbidden in ("tenant_id", "is_active", "parent_subdivision_id"):
        assert forbidden not in text
    list_params = {p["name"]: p for p in document["paths"]["/v1/subdivisions"]["get"]["parameters"]}
    assert list_params["limit"]["schema"] == {
        "type": "integer",
        "minimum": 1,
        "maximum": 100,
        "default": 20,
    }
    assert list_params["offset"]["schema"] == {"type": "integer", "minimum": 0, "default": 0}
    assert list_params["country_id"]["schema"] == {"type": "string", "format": "uuid"}
    assert list_params["locale_id"]["schema"] == {"type": "string", "format": "uuid"}
    coverage_params = {
        p["name"]: p for p in document["paths"]["/v1/subdivisions/coverage"]["get"]["parameters"]
    }
    assert coverage_params["country_id"]["required"] is True
    assert coverage_params["country_id"]["schema"] == {"type": "string", "format": "uuid"}
    assert coverage_params["snapshot_version"]["schema"] == {"type": "integer", "minimum": 1}
    assert coverage_params["snapshot_version"].get("required", False) is False
    resolve_params = {
        p["name"]: p for p in document["paths"]["/v1/subdivisions/resolve"]["get"]["parameters"]
    }
    assert resolve_params["code"]["required"] is True
    for operations in document["paths"].values():
        for operation in operations.values():
            assert "503" in operation["responses"]
