"""Aceptación de Time Zones (caja negra local): carga → consulta → búsqueda → selección →
resolución de alias → referencia desde un consumidor de prueba.

Usa Postgres real (testcontainers), migraciones con Alembic, las CLIs de cada catálogo como
subproceso y la API real compuesta por `app_from_environment` con `reference_reader`.
El catálogo es sintético (tests/fixtures/timezones.py), no el mundial oficial.
"""

import hashlib
import json
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import make_conninfo

from gi_common_reference.app import app_from_environment
from tests.acceptance.conftest import ROOT, Evidence
from tests.acceptance.cross_module_support import countries_snapshot
from tests.conftest import with_database
from tests.fixtures import countries as countries_fx
from tests.fixtures.regions import ES, locale_snapshot
from tests.fixtures.timezones import build_snapshot, timezone_id

pytest_plugins: list[str] = []


def _sha256(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


class Stack:
    def __init__(
        self, admin_url: str, loader_url: str, reader_url: str, work: Path, evidence: Evidence
    ) -> None:
        self.admin_url, self.loader_url, self.reader_url = admin_url, loader_url, reader_url
        self.work, self.evidence = work, evidence

    def cli(self, module: str, *args: str) -> subprocess.CompletedProcess[str]:
        env = {
            **os.environ,
            "PYTHONUTF8": "1",
            "PYTHONPATH": str(ROOT / "src"),
            "REFERENCE_DATABASE_URL": self.loader_url,
        }
        done = subprocess.run(
            [sys.executable, "-m", module, *args],
            env=env,
            capture_output=True,
            text=True,
            cwd=ROOT,
            timeout=300,
            check=False,
        )
        self.evidence.commands.append(
            {
                "command": f"python -m {module} {' '.join(args)}",
                "exit_code": done.returncode,
                "stdout": self.evidence.clean(done.stdout.strip()),
                "stderr": self.evidence.clean(done.stderr.strip()),
            }
        )
        return done

    def write(self, name: str, document: dict[str, Any]) -> Path:
        path = self.work / name
        data = json.dumps(document, ensure_ascii=False, indent=2).encode("utf-8")
        path.write_bytes(data)
        self.evidence.inputs[name] = _sha256(data)
        return path


@pytest.fixture(scope="module")
def evidence() -> Iterator[Evidence]:
    configured = os.environ.get("ACCEPTANCE_EVIDENCE_DIR")
    record = Evidence(Path(configured) if configured else None)
    yield record
    if record.directory is None:
        return
    record.directory.mkdir(parents=True, exist_ok=True)
    (record.directory / "inputs-sha256.json").write_text(
        json.dumps(record.inputs, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    (record.directory / "commands.json").write_text(
        json.dumps(record.commands, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    (record.directory / "http-transcripts.json").write_text(
        json.dumps(record.http, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


@pytest.fixture(scope="module")
def stack(
    postgres_with_roles: str, tmp_path_factory: pytest.TempPathFactory, evidence: Evidence
) -> Iterator[Stack]:
    import uuid

    from alembic import command

    from tests.conftest import alembic_config

    name = f"tzacc_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(postgres_with_roles, autocommit=True) as admin:
        admin.execute(f'CREATE DATABASE "{name}"')
    admin_url = with_database(postgres_with_roles, name)
    command.upgrade(alembic_config(admin_url), "head")
    with psycopg.connect(admin_url, autocommit=True) as conn:
        conn.execute("ALTER ROLE reference_loader LOGIN PASSWORD 'loader-pw'")
        conn.execute("ALTER ROLE reference_reader LOGIN PASSWORD 'reader-pw'")
    loader_url = make_conninfo(admin_url, user="reference_loader", password="loader-pw")
    reader_url = make_conninfo(admin_url, user="reference_reader", password="reader-pw")
    evidence.scrub = {"loader-pw": "<loader-pw>", "reader-pw": "<reader-pw>", name: "<base>"}
    work = tmp_path_factory.mktemp("tz_acceptance")
    stack = Stack(admin_url, loader_url, reader_url, work, evidence)
    try:
        yield stack
    finally:
        with psycopg.connect(postgres_with_roles, autocommit=True) as admin:
            admin.execute(f'DROP DATABASE "{name}" WITH (FORCE)')


def test_01_local_load_query_search_select_alias_consumer(stack: Stack) -> None:
    locales = stack.write("locale-snapshot.v1.json", locale_snapshot(1))
    regions = stack.write("region-snapshot.v1.json", countries_fx.regions_snapshot(1))
    countries = stack.write("country-snapshot.v1.json", countries_snapshot(1))
    timezones = stack.write("time-zones-snapshot.v1.json", build_snapshot(1))
    for module, path in (
        ("gi_common_reference.locales.interfaces.cli", locales),
        ("gi_common_reference.regions.interfaces.cli", regions),
        ("gi_common_reference.countries.interfaces.cli", countries),
        ("gi_common_reference.timezones.interfaces.cli", timezones),
    ):
        done = stack.cli(module, "incorporate", str(path))
        assert done.returncode == 0, (module, done.stdout, done.stderr)

    app = app_from_environment({"REFERENCE_READER_DATABASE_URL": stack.reader_url})
    client = TestClient(app, raise_server_exceptions=False)
    http = stack.evidence.http

    def get(path: str, params: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
        response = client.get(path, params=params)
        body = response.json()
        rendered = f"{path}?{json.dumps(params, sort_keys=True)}" if params else path
        http.append({"request": f"GET {rendered}", "status": response.status_code, "body": body})
        return response.status_code, body

    status, metadata = get("/v1/time-zones/version")
    assert status == 200
    assert metadata["snapshot_version"] == 1
    assert metadata["data"]["catalog_snapshot_version"] == 1
    assert metadata["data"]["tzdb_version"] == "2025b"
    assert metadata["data"]["runtime"]["compatible"] is True

    status, loaded = get(f"/v1/time-zones/{timezone_id('ny')}", {"locale_id": ES})
    assert status == 200 and loaded["data"]["label"] == "Hora del Este"

    status, searched = get(
        "/v1/time-zones",
        {
            "q": "nueva york",
            "locale_id": ES,
            "country_id": countries_fx.country_id("US"),
            "limit": 10,
        },
    )
    assert status == 200 and searched["data"]["total"] == 1
    selected = searched["data"]["items"][0]
    assert selected["timezone_id"] == timezone_id("ny")

    status, resolved = get("/v1/time-zones/resolve/US/Eastern")
    assert status == 200
    assert resolved["data"]["identifier"] == "US/Eastern"
    assert resolved["data"]["match"] == "alias"
    assert resolved["data"]["timezone"]["timezone_id"] == selected["timezone_id"]
    assert resolved["data"]["timezone"]["iana_name"] == selected["iana_name"]

    # Consumidor de prueba: referencia estable con FK real (no es un módulo de negocio).
    with psycopg.connect(stack.admin_url, autocommit=True) as conn:
        conn.execute("CREATE SCHEMA consumer_test")
        conn.execute(
            "CREATE TABLE consumer_test.establishment ("
            "establishment_id uuid PRIMARY KEY, timezone_id uuid NOT NULL "
            "REFERENCES reference.timezone (timezone_id))"
        )
        conn.execute(
            "INSERT INTO consumer_test.establishment VALUES (%s::uuid, %s::uuid)",
            ["00000000-0000-4000-8000-000000000001", selected["timezone_id"]],
        )
        joined = conn.execute(
            "SELECT t.iana_name FROM consumer_test.establishment e "
            "JOIN reference.timezone t USING (timezone_id)"
        ).fetchone()
        assert joined == ("America/New_York",)
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            with conn.transaction():
                conn.execute(
                    "INSERT INTO consumer_test.establishment VALUES (%s::uuid, %s::uuid)",
                    [
                        "00000000-0000-4000-8000-000000000002",
                        "00000000-0000-4000-8000-000000000099",
                    ],
                )

    # Consumidor de solo lectura: no puede escribir el catálogo.
    with psycopg.connect(stack.reader_url) as reader_conn:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with reader_conn.transaction():
                reader_conn.execute("DELETE FROM reference.country_timezone")


def test_02_alias_resolution_is_deterministic_and_unknown_is_explicit(stack: Stack) -> None:
    app = app_from_environment({"REFERENCE_READER_DATABASE_URL": stack.reader_url})
    client = TestClient(app, raise_server_exceptions=False)
    response = client.get("/v1/time-zones/resolve/Asia/Calcutta")
    assert response.status_code == 200
    body = response.json()
    assert body["data"]["match"] == "alias"
    assert body["data"]["timezone"]["iana_name"] == "Asia/Kolkata"
    assert body["data"]["timezone"]["timezone_id"] == timezone_id("kol")
    missing = client.get("/v1/time-zones/resolve/Mars/Olympus")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "identifier_not_found"
    assert client.post("/v1/time-zones", json={}).status_code == 405
