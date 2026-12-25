"""T3 (007): el comando de release como subproceso contra Postgres 16 real (CA-1–5, CA-7, CA-8).

El release es sintético y no productivo: los mismos builders deterministas que la aceptación
transversal de 006 (`tests/acceptance/cross_module_support.snapshots`), escritos como un
`catalogs/` de PREP con su `index.json`. El paquete instalado no trae SVG de bandera, así que
Countries declara excepciones (como en 006), salvo en el caso que prueba su falta.
"""

import hashlib
import json
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import psycopg
import pytest
from alembic import command as alembic_command

from tests.acceptance import cross_module_support as cross
from tests.conftest import alembic_config
from tests.fixtures import countries as countries_fx

ROOT = Path(__file__).resolve().parents[2]
GRAPH = ROOT / "docs" / "dependency-graph.json"
ORDER = (
    "locales",
    "regions",
    "countries",
    "subdivisions",
    "currencies",
    "units",
    "timezones",
)
SNAPSHOT_TABLES = {
    "locales": "locale_snapshot",
    "regions": "region_snapshot",
    "countries": "country_snapshot",
    "subdivisions": "subdivision_snapshot",
    "currencies": "currency_snapshot",
    "units": "unit_snapshot",
    "timezones": "timezone_snapshot",
}


def write_release(directory: Path, documents: dict[str, dict[str, Any]]) -> Path:
    """`directory/catalogs/` como lo publica PREP: un snapshot por catálogo e `index.json`."""
    index: dict[str, list[dict[str, Any]]] = {}
    for catalog, document in documents.items():
        version = document["snapshot_version"]
        relative = f"catalogs/{catalog}/{catalog}-snapshot.v{version}.json"
        data = json.dumps(document, ensure_ascii=False, indent=2).encode("utf-8")
        (directory / relative).parent.mkdir(parents=True, exist_ok=True)
        (directory / relative).write_bytes(data)
        entry = {
            "version": version,
            "file": relative,
            "sha256": "sha256:" + hashlib.sha256(data).hexdigest(),
            "content_digest": document.get("content_digest"),
        }
        if catalog == "countries":
            entry["assets"] = f"catalogs/countries/country-snapshot.v{version}.flags"
        index[catalog] = [entry]
    (directory / "catalogs" / "index.json").write_text(
        json.dumps({"catalogs": index}, indent=2), encoding="utf-8"
    )
    return directory / "catalogs"


def release(url: str, *args: str) -> subprocess.CompletedProcess[str]:
    env = {k: v for k, v in os.environ.items() if k != "REFERENCE_DATABASE_URL"}
    # El grafo no se empaqueta en el wheel: con el paquete instalado hay que indicar `--graph`.
    if "--graph" not in args:
        args = (*args, "--graph", str(GRAPH))
    done = subprocess.run(
        [sys.executable, "-m", "gi_common_reference.release.cli", *args],
        env={**env, "REFERENCE_DATABASE_URL": url, "PYTHONUTF8": "1"},
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=ROOT,
        timeout=600,
        check=False,
    )
    password = urlsplit(url).password or ""
    for stream in (done.stdout, done.stderr):  # CA-8: nunca la URL ni la contraseña
        assert url not in stream
        assert not password or password not in stream
    return done


def snapshots_in(url: str) -> dict[str, list[tuple[int, str]]]:
    with psycopg.connect(url) as conn:
        return {
            catalog: [
                (int(row[0]), str(row[1]))
                for row in conn.execute(
                    f"SELECT snapshot_version, content_digest FROM reference.{table} "
                    "ORDER BY snapshot_version"
                ).fetchall()
            ]
            for catalog, table in SNAPSHOT_TABLES.items()
        }


def summary(stdout: str) -> dict[str, str]:
    lines = stdout.split("RESUMEN (", 1)[1].splitlines()[1:]
    found = {}
    for line in lines:
        if line.startswith("  ") and not line.startswith("  ("):
            name, text = line.strip().split(None, 1)
            found[name] = text.strip()
    return found


def started(stdout: str) -> list[str]:
    """Catálogos en el orden en que el comando ejecutó su CLI."""
    return [
        line.split()[0].lstrip("[")
        for line in stdout.splitlines()
        if line.startswith("[") and " python -m " in line and "check-integrity" not in line
    ]


@pytest.fixture
def url(database_factory: Callable[[], str]) -> str:
    return database_factory()


def test_a_full_release_is_incorporated_in_order_and_a_rerun_is_noop(
    url: str, tmp_path: Path
) -> None:
    """CA-1, CA-2."""
    catalogs = write_release(tmp_path, cross.snapshots())
    first = release(url, "incorporate", str(catalogs))
    assert first.returncode == 0, first.stdout + first.stderr
    assert started(first.stdout) == list(ORDER)
    assert summary(first.stdout) == {
        **{catalog: "v1 INCORPORADO" for catalog in ORDER},
        "integridad": "INTEGRO",
    }
    assert "[currencies check-integrity] INTEGRO" in first.stdout
    state = snapshots_in(url)
    assert {catalog: [v for v, _ in rows] for catalog, rows in state.items()} == {
        catalog: [1] for catalog in ORDER
    }

    again = release(url, "incorporate", str(catalogs))
    assert again.returncode == 0, again.stdout + again.stderr
    assert summary(again.stdout) == {
        **{catalog: "v1 NO-OP" for catalog in ORDER},
        "integridad": "INTEGRO",
    }
    assert snapshots_in(url) == state


def test_the_release_stops_at_the_first_rejection_and_resumes_after_fixing_it(
    url: str, tmp_path: Path
) -> None:
    """CA-3: parada en el rechazo, atomicidad por catálogo y reanudación idempotente."""
    documents = cross.snapshots()
    broken = write_release(
        tmp_path / "broken", {**documents, "countries": cross.countries_with_ghost_region(1)}
    )
    stopped = release(url, "incorporate", str(broken))
    assert stopped.returncode == 1, stopped.stdout + stopped.stderr
    assert started(stopped.stdout) == ["locales", "regions", "countries"]
    assert "[countries v1] RECHAZADO snapshot_version=1" in stopped.stderr
    assert "RECHAZADO en countries v1: el release se detiene" in stopped.stderr
    assert summary(stopped.stdout) == {
        "locales": "v1 INCORPORADO",
        "regions": "v1 INCORPORADO",
        "countries": "v1 RECHAZADO",
        "subdivisions": "v1 NO EJECUTADO",
        "currencies": "v1 NO EJECUTADO",
        "units": "v1 NO EJECUTADO",
        "timezones": "v1 NO EJECUTADO",
        "integridad": "NO EJECUTADO",
    }
    state = snapshots_in(url)
    assert [catalog for catalog, rows in state.items() if rows] == ["locales", "regions"]

    fixed = write_release(tmp_path / "fixed", documents)
    resumed = release(url, "incorporate", str(fixed))
    assert resumed.returncode == 0, resumed.stdout + resumed.stderr
    assert summary(resumed.stdout) == {
        "locales": "v1 NO-OP",
        "regions": "v1 NO-OP",
        "countries": "v1 INCORPORADO",
        "subdivisions": "v1 INCORPORADO",
        "currencies": "v1 INCORPORADO",
        "units": "v1 INCORPORADO",
        "timezones": "v1 INCORPORADO",
        "integridad": "INTEGRO",
    }


def test_a_snapshot_whose_sha256_differs_writes_nothing(url: str, tmp_path: Path) -> None:
    """CA-4."""
    catalogs = write_release(tmp_path, cross.snapshots())
    target = catalogs / "currencies" / "currencies-snapshot.v1.json"
    target.write_bytes(target.read_bytes().replace(b'"ARS"', b'"ARX"', 1))
    done = release(url, "incorporate", str(catalogs))
    assert done.returncode == 2, done.stdout + done.stderr
    assert "no se tocó la base" in done.stderr
    assert "currencies v1: el sha256 de currencies-snapshot.v1.json no coincide" in done.stderr
    assert " python -m " not in done.stdout
    assert all(rows == [] for rows in snapshots_in(url).values())


def test_diff_writes_nothing_and_reports_noop_once_incorporated(url: str, tmp_path: Path) -> None:
    """CA-5."""
    catalogs = write_release(tmp_path, cross.snapshots())
    preview = release(url, "diff", str(catalogs))
    assert preview.returncode == 0, preview.stdout + preview.stderr
    assert all(rows == [] for rows in snapshots_in(url).values())
    table = summary(preview.stdout)
    assert table["locales"] == table["regions"] == "v1 SIN DIFF"
    assert all(
        table[c].endswith("(provisional)")
        for c in ("countries", "subdivisions", "currencies", "units", "timezones")
    )
    assert started(preview.stdout) == [
        "countries",
        "subdivisions",
        "currencies",
        "units",
        "timezones",
    ]

    assert release(url, "incorporate", str(catalogs)).returncode == 0
    state = snapshots_in(url)
    after = release(url, "diff", str(catalogs))
    assert after.returncode == 0, after.stdout + after.stderr
    assert summary(after.stdout) == {
        "locales": "v1 SIN DIFF",
        "regions": "v1 SIN DIFF",
        "countries": "v1 NO-OP",
        "subdivisions": "v1 NO-OP",
        "currencies": "v1 NO-OP",
        "units": "v1 NO-OP",
        "timezones": "v1 NO-OP",
        "integridad": "INTEGRO",
    }
    assert snapshots_in(url) == state


def test_missing_flags_are_a_clear_countries_rejection(url: str, tmp_path: Path) -> None:
    """CA-7: Countries declara banderas que el paquete instalado no trae."""
    with_flags = countries_fx.build_snapshot(1)
    assert with_flags["flags"], "el builder de 003 declara banderas"
    for item in with_flags["flags"]:  # el paquete ya trae las banderas reales: nombres ausentes
        item["asset_path"] = "missing-" + item["asset_path"]
    with_flags = countries_fx.seal(with_flags)
    catalogs = write_release(tmp_path, {**cross.snapshots(), "countries": with_flags})
    done = release(url, "incorporate", str(catalogs))
    assert done.returncode == 1, done.stdout + done.stderr
    assert "RF-49" in done.stderr and "el asset no existe en el repositorio" in done.stderr
    assert "las banderas de Countries son package-data: este comando no las copia" in done.stderr
    assert "catalogs/countries/country-snapshot.v1.flags" in done.stderr
    assert summary(done.stdout)["countries"] == "v1 RECHAZADO"


def without(documents: dict[str, dict[str, Any]], name: str) -> dict[str, dict[str, Any]]:
    return {catalog: document for catalog, document in documents.items() if catalog != name}


def test_a_release_without_timezones_is_accepted_and_a_later_one_adds_it(
    url: str, tmp_path: Path
) -> None:
    """010 RF-24: transición. Primero un release sin Time Zones, sobre una base sin la migración
    0007; después se migra y llega un release que lo publica."""
    alembic_command.downgrade(alembic_config(url), "0006")
    documents = cross.snapshots()
    partial = write_release(tmp_path / "partial", without(documents, "timezones"))
    omitted = "OMITIDO (opcional; el release no lo declara)"

    preview = release(url, "diff", str(partial))
    assert preview.returncode == 0, preview.stdout + preview.stderr
    assert summary(preview.stdout)["timezones"] == omitted

    first = release(url, "incorporate", str(partial))
    assert first.returncode == 0, first.stdout + first.stderr
    assert "aviso: el release no declara timezones" in first.stderr
    assert started(first.stdout) == [c for c in ORDER if c != "timezones"]
    assert summary(first.stdout) == {
        **{catalog: "v1 INCORPORADO" for catalog in ORDER},
        "timezones": omitted,
        "integridad": "INTEGRO",
    }
    with psycopg.connect(url) as conn:
        assert conn.execute("SELECT to_regclass('reference.timezone_snapshot')").fetchone() == (
            None,
        )
    alembic_command.upgrade(alembic_config(url), "head")
    assert snapshots_in(url)["timezones"] == []

    full = write_release(tmp_path / "full", documents)
    upgraded = release(url, "incorporate", str(full))
    assert upgraded.returncode == 0, upgraded.stdout + upgraded.stderr
    assert summary(upgraded.stdout) == {
        **{catalog: "v1 NO-OP" for catalog in ORDER},
        "timezones": "v1 INCORPORADO",
        "integridad": "INTEGRO",
    }
    state = snapshots_in(url)
    assert [v for v, _ in state["timezones"]] == [1]

    after = release(url, "diff", str(partial))  # omitirlo no toca lo ya incorporado
    assert after.returncode == 0, after.stdout + after.stderr
    assert summary(after.stdout)["timezones"] == omitted
    assert release(url, "incorporate", str(partial)).returncode == 0
    assert snapshots_in(url) == state


@pytest.mark.parametrize("command", ["incorporate", "diff"])
def test_a_missing_mandatory_or_an_unknown_catalog_writes_nothing(
    url: str, tmp_path: Path, command: str
) -> None:
    documents = without(cross.snapshots(), "timezones")
    missing = write_release(tmp_path / "missing", without(documents, "units"))
    done = release(url, command, str(missing))
    assert done.returncode == 2, done.stdout + done.stderr
    assert "el índice no declara el catálogo units" in done.stderr
    unknown = write_release(
        tmp_path / "unknown", {**documents, "languages": {"snapshot_version": 1}}
    )
    done = release(url, command, str(unknown))
    assert done.returncode == 2, done.stdout + done.stderr
    assert "el índice declara languages, que no está en el grafo" in done.stderr
    assert " python -m " not in done.stdout
    assert all(rows == [] for rows in snapshots_in(url).values())
