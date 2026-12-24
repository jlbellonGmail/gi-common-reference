"""Aceptación de Administrative Subdivisions con fixtures sintéticos (spec 009 CA-1..CA-8).

Caja negra local: CLI como subproceso contra Postgres 16 real, API con lector
`reference_reader`, rechazo atómico y medición p95 del servicio de búsqueda con volumen
sintético. NO es aceptación de cobertura mundial ni de producción.
"""

import copy
import json
import os
import subprocess
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import psycopg
from fastapi.testclient import TestClient
from psycopg.conninfo import make_conninfo

from gi_common_reference.bootstrap import (
    postgres_country_repository,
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
    incorporate_snapshot as incorporate_subdivisions,
)
from gi_common_reference.subdivisions.application.queries import list_subdivisions
from gi_common_reference.subdivisions.interfaces.http import create_api
from tests.fixtures import countries as countries_fx
from tests.fixtures import subdivisions as fx
from tests.fixtures.countries import FLAGS_DIR, regions_snapshot
from tests.fixtures.countries import POLICY as COUNTRY_POLICY
from tests.fixtures.regions import EN, FR, locale_snapshot

ROOT = Path(__file__).resolve().parents[2]


def seed(url: str) -> None:
    incorporate_locales(locale_snapshot(1), postgres_repository(url))
    incorporate_regions(regions_snapshot(1), postgres_region_repository(url), required_locales())
    result = incorporate_countries(
        countries_fx.build_snapshot(1),
        postgres_country_repository(url),
        COUNTRY_POLICY,
        DirectoryFlagStore(FLAGS_DIR),
    )
    assert result.outcome is CountryOutcome.INCORPORATED, result.violations


def run_cli(url: str, command: str, path: Path) -> subprocess.CompletedProcess[str]:
    env = {
        **os.environ,
        "PYTHONUTF8": "1",
        "PYTHONPATH": str(ROOT / "src"),
        "REFERENCE_DATABASE_URL": url,
    }
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "gi_common_reference.subdivisions.interfaces.cli",
            command,
            str(path),
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=300,
        check=False,
    )


def write_snapshot(directory: Path, name: str, document: dict[str, Any]) -> Path:
    path = directory / name
    path.write_text(json.dumps(document, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def tables_state(url: str) -> dict[str, str]:
    tables = (
        "subdivision_snapshot",
        "subdivision",
        "subdivision_locale",
        "subdivision_alias",
        "subdivision_coverage",
        "subdivision_recoding",
    )
    with psycopg.connect(url) as conn:
        result: dict[str, str] = {}
        for table in tables:
            row = conn.execute(
                f"SELECT count(*), coalesce(md5(string_agg(t::text, '|' ORDER BY t::text)), '') "
                f"FROM reference.{table} t"
            ).fetchone()
            assert row is not None
            result[table] = f"{row[0]}:{row[1]}"
        return result


def test_cli_incorporation_is_reproducible_idempotent_and_atomic(
    database_url: str, tmp_path: Path
) -> None:
    seed(database_url)
    v1 = write_snapshot(tmp_path, "v1.json", fx.snapshot_v1())
    run = run_cli(database_url, "incorporate", v1)
    assert run.returncode == 0, run.stdout + run.stderr
    assert "INCORPORADO snapshot_version=1" in run.stdout
    after_v1 = tables_state(database_url)

    again = run_cli(database_url, "incorporate", v1)
    assert again.returncode == 0, again.stdout + again.stderr
    assert "NO-OP snapshot_version=1" in again.stdout
    assert tables_state(database_url) == after_v1

    diff_v2 = write_snapshot(tmp_path, "v2.json", fx.snapshot_v2())
    preview = run_cli(database_url, "diff", diff_v2)
    assert preview.returncode == 0, preview.stdout + preview.stderr
    assert "DIFF snapshot_version=2" in preview.stdout
    assert tables_state(database_url) == after_v1

    v2 = run_cli(database_url, "incorporate", diff_v2)
    assert v2.returncode == 0, v2.stdout + v2.stderr
    assert "INCORPORADO snapshot_version=2" in v2.stdout
    after_v2 = tables_state(database_url)

    invalid = copy.deepcopy(fx.snapshot_v2())
    invalid["snapshot_version"] = 3
    invalid["subdivisions"][0]["category"] = "department"
    bad = write_snapshot(tmp_path, "bad.json", fx.seal(invalid))
    rejected = run_cli(database_url, "incorporate", bad)
    assert rejected.returncode == 1, rejected.stdout + rejected.stderr
    assert "RECHAZADO" in rejected.stderr and "CA-4" in rejected.stderr
    assert tables_state(database_url) == after_v2

    with psycopg.connect(database_url) as conn:
        row = conn.execute(
            "SELECT subdivision_id::text, status FROM reference.subdivision WHERE iso_code = 'AR-J'"
        ).fetchone()
        assert row == (fx.subdivision_id("ar-j"), "inactive")
        new_row = conn.execute(
            "SELECT subdivision_id::text FROM reference.subdivision WHERE iso_code = 'US-DC'"
        ).fetchone()
        assert new_row == (fx.subdivision_id("us-dc"),)


def test_consumer_flow_search_select_resolve_and_fallback(database_url: str) -> None:
    seed(database_url)
    repo = postgres_subdivision_repository(database_url)
    for document in (fx.snapshot_v1(), fx.snapshot_v2()):
        result = incorporate_subdivisions(
            document,
            repo,
            subdivision_required_locales(),
            subdivision_selection_profile(),
        )
        assert result.outcome.value == "incorporated", result.violations

    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute("ALTER ROLE reference_reader LOGIN PASSWORD 'reader-pw'")
    reader_url = make_conninfo(database_url, user="reference_reader", password="reader-pw")
    client = TestClient(create_api(postgres_subdivision_reader(reader_url)))

    # Consumidor de prueba: país elegido, texto tipeado, selección y devolución del país.
    chosen_country = countries_fx.country_id("AR")
    response = client.get(
        "/v1/subdivisions",
        params={"country_id": chosen_country, "q": "cor", "locale_id": EN},
    )
    assert response.status_code == 200, response.text
    items = response.json()["data"]
    assert items
    selected = items[0]
    assert selected["subdivision_id"] == fx.subdivision_id("ar-c")
    assert selected["country_id"] == chosen_country
    assert selected["name_is_fallback"] is False

    # Al cambiar de país, el consumidor invalida una selección incompatible: la subdivisión
    # seleccionada no pertenece a los resultados del nuevo país.
    other_country = countries_fx.country_id("US")
    other_results = client.get(
        "/v1/subdivisions", params={"country_id": other_country, "locale_id": EN}
    )
    assert other_results.status_code == 200
    assert selected["subdivision_id"] not in {
        item["subdivision_id"] for item in other_results.json()["data"]
    }

    # Texto libre no crea datos globales; resolución posterior por identidad.
    ghost = client.get("/v1/subdivisions/resolve", params={"code": "AR-NO"})
    assert ghost.status_code == 404
    by_id = client.get(f"/v1/subdivisions/{selected['subdivision_id']}", params={"locale_id": FR})
    assert by_id.status_code == 200
    assert by_id.json()["data"]["name_is_fallback"] is True
    assert by_id.json()["data"]["name_locale_code"] == "en"

    coverage = client.get("/v1/subdivisions/coverage", params={"country_id": chosen_country})
    assert coverage.status_code == 200 and coverage.json()["data"]["status"] == "complete"


def test_all_retired_country_keeps_complete_coverage_and_historical_query(
    database_url: str,
) -> None:
    """Un país con todas sus subdivisiones retiradas sigue `complete` (cobertura histórica)."""
    seed(database_url)
    repo = postgres_subdivision_repository(database_url)
    for document in (fx.snapshot_v1(), fx.snapshot_v2()):
        result = incorporate_subdivisions(
            document, repo, subdivision_required_locales(), subdivision_selection_profile()
        )
        assert result.outcome.value == "incorporated", result.violations
    v3 = copy.deepcopy(fx.snapshot_v2())
    v3["snapshot_version"] = 3
    for item in v3["subdivisions"]:
        if item["country_id"] == countries_fx.country_id("AR") and item["status"] == "active":
            item["status"] = "inactive"
            item["valid_to"] = "2027-01-01"
    result = incorporate_subdivisions(
        fx.seal(v3), repo, subdivision_required_locales(), subdivision_selection_profile()
    )
    assert result.outcome.value == "incorporated", result.violations
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute("ALTER ROLE reference_reader LOGIN PASSWORD 'reader-pw'")
    reader_url = make_conninfo(database_url, user="reference_reader", password="reader-pw")
    client = TestClient(create_api(postgres_subdivision_reader(reader_url)))
    ar = countries_fx.country_id("AR")
    current = client.get("/v1/subdivisions/coverage", params={"country_id": ar})
    assert current.status_code == 200
    assert current.json()["snapshot_version"] == 3
    assert current.json()["data"]["status"] == "complete"
    for version in ("1", "2", "3"):
        historic = client.get(
            "/v1/subdivisions/coverage",
            params={"country_id": ar, "snapshot_version": version},
        )
        assert historic.status_code == 200
        assert historic.json()["snapshot_version"] == int(version)
        assert historic.json()["data"]["status"] == "complete"
    active = client.get("/v1/subdivisions", params={"country_id": ar, "locale_id": EN})
    assert active.status_code == 200
    assert active.json()["data"] == []
    assert active.json()["coverage"]["status"] == "complete"
    all_rows = client.get(
        "/v1/subdivisions",
        params={"country_id": ar, "locale_id": EN, "status": "all"},
    )
    assert all_rows.status_code == 200
    assert {item["status"] for item in all_rows.json()["data"]} == {"inactive"}
    resolved = client.get("/v1/subdivisions/resolve", params={"code": "AR-B"})
    assert resolved.status_code == 200 and resolved.json()["data"]["status"] == "inactive"


def test_historical_coverage_returns_requested_version_state(database_url: str) -> None:
    """Prueba que `?snapshot_version=` lee la fila histórica y no la cobertura vigente."""
    seed(database_url)
    repo = postgres_subdivision_repository(database_url)
    policy, profile = subdivision_required_locales(), subdivision_selection_profile()
    assert (
        incorporate_subdivisions(fx.snapshot_v1(), repo, policy, profile).outcome.value
        == "incorporated"
    )
    v2 = copy.deepcopy(fx.snapshot_v2())
    pr_id = str(uuid.uuid5(fx.NAMESPACE, "subdivision:pr-complete"))
    v2["subdivisions"].append(
        {
            "subdivision_id": pr_id,
            "country_id": countries_fx.country_id("PR"),
            "iso_code": "PR-SJ",
            "category": "territory",
            "status": "active",
            "valid_from": "2026-01-01",
            "valid_to": None,
            "successor_subdivision_ids": [],
        }
    )
    v2["subdivision_names"] += [
        {"subdivision_id": pr_id, "locale_id": fx.EN, "name": "San Juan"},
        {"subdivision_id": pr_id, "locale_id": fx.ES, "name": "San Juan"},
    ]
    for row in v2["coverage"]:
        if row["country_id"] == countries_fx.country_id("PR"):
            row["status"] = "complete"
            row["justification"] = "Cobertura sintética completa en v2"
    result = incorporate_subdivisions(fx.seal(v2), repo, policy, profile)
    assert result.outcome.value == "incorporated", result.violations
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute("ALTER ROLE reference_reader LOGIN PASSWORD 'reader-pw'")
    reader_url = make_conninfo(database_url, user="reference_reader", password="reader-pw")
    client = TestClient(create_api(postgres_subdivision_reader(reader_url)))
    pr = countries_fx.country_id("PR")
    current = client.get("/v1/subdivisions/coverage", params={"country_id": pr})
    assert current.status_code == 200
    assert current.json()["snapshot_version"] == 2
    assert current.json()["data"]["status"] == "complete"
    old = client.get(
        "/v1/subdivisions/coverage",
        params={"country_id": pr, "snapshot_version": "1"},
    )
    assert old.status_code == 200
    assert old.json()["snapshot_version"] == 1
    assert old.json()["data"]["status"] == "pending"
    requested_current = client.get(
        "/v1/subdivisions/coverage",
        params={"country_id": pr, "snapshot_version": "2"},
    )
    assert requested_current.status_code == 200
    assert requested_current.json()["data"]["status"] == "complete"


def _volume_snapshot(count: int = 1000) -> dict[str, Any]:
    base = copy.deepcopy(fx.snapshot_v2())
    base["snapshot_version"] = 3
    namespace = uuid.UUID("55555555-6666-7777-8888-999999999999")
    for index in range(count):
        sid = str(uuid.uuid5(namespace, f"perf:{index}"))
        base["subdivisions"].append(
            {
                "subdivision_id": sid,
                "country_id": countries_fx.country_id("AR"),
                "iso_code": f"AR-{index:03d}",
                "category": "province",
                "status": "active",
                "valid_from": "2026-01-01",
                "valid_to": None,
                "successor_subdivision_ids": [],
            }
        )
        base["subdivision_names"] += [
            {"subdivision_id": sid, "locale_id": fx.EN, "name": f"Synthetic Province {index:03d}"},
            {"subdivision_id": sid, "locale_id": fx.ES, "name": f"Provincia Sintética {index:03d}"},
        ]
        base["subdivision_aliases"].append(
            {"subdivision_id": sid, "locale_id": fx.EN, "alias": f"SP{index:03d}"}
        )
    return fx.seal(base)


def test_search_p95_under_200ms_with_synthetic_volume(database_url: str) -> None:
    """Objetivo de búsqueda p95 ≤ 200 ms del lado servidor con fixture sintética.

    Dataset: ~1015 subdivisiones, 2 locales obligatorios y ~1015 alias; 4 hilos concurrentes,
    200 solicitudes mezclando prefijo, alias y texto; entorno local Windows + Postgres 16
    testcontainers, `limit=20`. No demuestra escala mundial real (ver README de aceptación).
    """
    seed(database_url)
    result = incorporate_subdivisions(
        _volume_snapshot(),
        postgres_subdivision_repository(database_url),
        subdivision_required_locales(),
        subdivision_selection_profile(),
    )
    assert result.outcome.value == "incorporated", result.violations
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute("ALTER ROLE reference_reader LOGIN PASSWORD 'reader-pw'")
    reader_url = make_conninfo(database_url, user="reference_reader", password="reader-pw")
    reader = postgres_subdivision_reader(reader_url)
    queries = (
        "sintetica 5",
        "synthetic prov",
        "sp12",
        "cordoba",
        "ar-",
    )

    def one(index: int) -> float:
        started = time.perf_counter()
        response = list_subdivisions(
            reader,
            q=queries[index % len(queries)],
            locale_id=EN,
            limit="20",
            offset="0",
        )
        elapsed = time.perf_counter() - started
        assert response.status == "found"
        return elapsed

    # Calentamiento concurrente (no entra en la medición): establece y calienta el pool de 4
    # conexiones y los statements preparados del lector antes de medir el estado estacionario.
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(one, range(20)))
    with ThreadPoolExecutor(max_workers=4) as pool:
        durations = sorted(pool.map(one, range(200)))
    p95 = durations[int(0.95 * (len(durations) - 1))]
    median = durations[len(durations) // 2]
    print(
        f"\nBUSQUEDA p95={p95 * 1000:.2f}ms mediana={median * 1000:.2f}ms "
        f"max={durations[-1] * 1000:.2f}ms requests={len(durations)} "
        "dataset=1015 subdivisiones/4 hilos/Postgres16-local"
    )
    assert p95 <= 0.2, f"p95 {p95 * 1000:.2f}ms > 200ms"
