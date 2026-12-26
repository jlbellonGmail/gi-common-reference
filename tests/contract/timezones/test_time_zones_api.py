"""Contrato HTTP de Time Zones: OpenAPI publicado = generado, errores y solo lectura."""

import json
import tomllib
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from gi_common_reference.app import (
    belongs_to_time_zones,
    create_catalog_app,
    openapi_document,
    time_zones_openapi_document,
)
from gi_common_reference.timezones.interfaces.http import OPENAPI_URL, create_api
from tests.fixtures.timezones import build_snapshot
from tests.fixtures.timezones_reader import InMemoryTimeZoneReader
from tests.unit.timezones.test_queries import FakeRuntime

ROOT = Path(__file__).resolve().parents[3]
PUBLISHED = ROOT / "contracts" / "time-zones-api.v1.openapi.json"


def client(
    document: dict[str, Any] | None = None, runtime: FakeRuntime | None = None
) -> TestClient:
    from tests.fixtures.countries import country_id
    from tests.fixtures.regions import EN, ES, FR

    reader = InMemoryTimeZoneReader(
        build_snapshot() if document is None else document,
        locale_ids={EN, ES, FR},
        country_ids={country_id("AR"), country_id("US"), country_id("CA")},
    )
    return TestClient(create_api(reader, runtime or FakeRuntime()), raise_server_exceptions=False)


def openapi_unused() -> Any:
    """Lector o almacén que la prueba nunca llega a usar."""
    return object()


def test_published_openapi_equals_generated_document() -> None:
    published = json.loads(PUBLISHED.read_text("utf-8"))
    assert time_zones_openapi_document() == published
    assert OPENAPI_URL == "/v1/openapi/time-zones.json"
    assert published["paths"].keys() == {
        "/v1/time-zones",
        "/v1/time-zones/version",
        "/v1/time-zones/resolve/{identifier}",
        "/v1/time-zones/by-country/{country_id}",
        "/v1/time-zones/{timezone_id}",
    }
    list_responses = published["paths"]["/v1/time-zones"]["get"]["responses"]
    assert {"200", "404", "422", "503"} <= set(list_responses)


def test_openapi_existing_contracts_are_unchanged() -> None:
    # La app compone un documento por catálogo; el de locales sigue intacto como documento base.
    assert "/v1/locales" in openapi_document()["paths"]
    assert "/v1/time-zones" not in openapi_document()["paths"]


def test_app_dispatch_recognizes_time_zones_paths() -> None:
    assert belongs_to_time_zones("/v1/time-zones")
    assert belongs_to_time_zones("/v1/time-zones/version")
    assert belongs_to_time_zones("/v1/openapi/time-zones.json")
    assert not belongs_to_time_zones("/v1/time-zones-other")


def test_empty_catalog_and_metadata_shape() -> None:
    api = client({})
    # un snapshot inexistente no es válido para el lector en memoria; el catálogo vacío se prueba
    # con el lector sin documento en test_queries. Aquí se valida el sobre y los errores base.
    version = api.get("/v1/time-zones/version")
    assert version.status_code == 200
    assert set(version.json()) == {"snapshot_version", "data"}


def test_search_contract_errors_and_read_only() -> None:
    api = client()
    ok = api.get(
        "/v1/time-zones",
        params={"q": "nueva york", "locale_id": "7d74e7f4-4dd7-4a85-a540-09d2393b9a91"},
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["data"]["total"] == 1
    assert ok.json()["data"]["items"][0]["label"] == "Hora del Este"
    assert api.get("/v1/time-zones", params={"limit": 0}).json()["error"]["code"] == "invalid_limit"
    assert (
        api.get("/v1/time-zones", params={"include_inactive": "maybe"}).json()["error"]["code"]
        == "invalid_parameter"
    )
    assert (
        api.get("/v1/time-zones", params={"locale_id": "bad"}).json()["error"]["code"]
        == "invalid_locale_id"
    )
    assert api.get("/v1/time-zones", params={"q": "   "}).json()["error"]["code"] == "invalid_query"
    missing_country = api.get(
        "/v1/time-zones", params={"country_id": "00000000-0000-4000-8000-000000000000"}
    )
    assert missing_country.status_code == 404
    assert missing_country.json()["error"]["code"] == "country_not_found"
    assert api.get("/v1/time-zones/not-a-uuid").json()["error"]["code"] == "invalid_timezone_id"
    assert api.get("/v1/time-zones/resolve/bad name").status_code == 422
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        assert api.request(method, "/v1/time-zones", json={}).status_code == 405


def test_runtime_incompatibility_is_explicit_in_metadata() -> None:
    api = client(runtime=FakeRuntime({"America/New_York", "Asia/Kolkata"}))
    body = api.get("/v1/time-zones/version").json()["data"]
    assert body["runtime"]["compatible"] is False
    assert body["runtime"]["unavailable_zones"] == ["America/New_York", "Asia/Kolkata"]
    assert body["runtime"]["tzdb_version"] == "2026e-fake"


def test_runtime_tzdb_version_may_be_null_when_undetectable() -> None:
    class NoTzdbRuntime(FakeRuntime):
        def tzdb_version(self, iana_names: Sequence[str] = ()) -> str | None:
            return None

    api = client(runtime=NoTzdbRuntime())
    assert api.get("/v1/time-zones/version").json()["data"]["runtime"]["tzdb_version"] is None


def test_tzdata_fallback_used_by_the_runtime_is_a_declared_dependency() -> None:
    # Sin datos de sistema `zoneinfo` depende del paquete: no basta con que llegue como transitiva.
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))
    assert "tzdata>=2026.6" in pyproject["project"]["dependencies"]


@pytest.mark.parametrize("path", ["/v1/time-zones", "/v1/time-zones/version"])
@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_a_write_is_405_with_the_stable_envelope(method: str, path: str) -> None:
    response = client().request(method, path, json={})
    assert response.status_code == 405
    assert response.json() == {
        "snapshot_version": None,
        "error": {"code": "method_not_allowed", "message": "método no permitido"},
    }
    assert response.headers["allow"] == "GET"


@pytest.mark.parametrize(
    "path",
    ["/v1/time-zones/", "/v1/time-zones/a/b", "/v1/time-zones/version/extra"],
)
def test_an_unknown_route_is_404_with_the_stable_envelope(path: str) -> None:
    response = client().get(path)
    assert response.status_code == 404
    assert response.json() == {
        "snapshot_version": None,
        "error": {"code": "not_found", "message": "no encontrado"},
    }


def test_the_composed_app_keeps_the_time_zones_envelope_and_other_catalogs_as_they_were() -> None:
    reader = InMemoryTimeZoneReader(None, locale_ids=set(), country_ids=set())
    app = create_catalog_app(
        openapi_unused(),
        openapi_unused(),
        openapi_unused(),
        openapi_unused(),
        time_zones_reader=reader,
        time_zone_runtime=FakeRuntime(),
    )
    api = TestClient(app)
    assert api.post("/v1/time-zones").json()["error"]["code"] == "method_not_allowed"
    assert api.get("/v1/time-zones/a/b").json()["error"]["code"] == "not_found"
    # Locale conserva la respuesta por defecto del framework.
    assert api.post("/v1/locales").json() == {"detail": "Method Not Allowed"}
    assert api.get("/v1/time-zones-other").json() == {"detail": "Not Found"}
