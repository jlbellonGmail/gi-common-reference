"""Aceptación de la incorporación real de Administrative Subdivisions PREP v1.

Ejecuta, contra un PostgreSQL 16 descartable local (testcontainers, solo 127.0.0.1):

1. Verificación de integridad del snapshot de PREP: sha256 del archivo, content_digest,
   schema, conteos, cobertura y coherencia con Countries/Locale/Perfil v1.
2. Migración real con `alembic upgrade head` desde este checkout.
3. Incorporación de dependencias (Locales, Regions, Countries) y de Subdivisions con las
   CLIs reales; `diff` previo a incorporar; segunda incorporación NO-OP; rechazo atómico
   de un snapshot inválido sin cambios persistidos.
4. Consultas representativas a la API real (`uvicorn`, rol `reference_reader`).

No modifica PREP ni duplica snapshots: recibe `--prep` apuntando a un checkout/export de
PREP (solo lectura) y lee sus `catalogs/index.json` y snapshots. Deja la evidencia en
`acceptance/subdivisions/prep-v1/evidence/`.

Uso (desde la raíz de REFERENCE, con Docker ya en ejecución):

    python tools/acceptance/subdivisions_prep_v1_acceptance.py --prep <ruta-a-PREP>

Requiere `testcontainers[postgres]` (ya en `.[dev]`).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import psycopg
from jsonschema import Draft202012Validator
from psycopg import sql
from testcontainers.community.postgres import PostgresContainer

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "acceptance" / "subdivisions" / "prep-v1" / "evidence"
sys.path.insert(0, str(ROOT / "src"))

from gi_common_reference.subdivisions.domain.digest import (  # noqa: E402
    content_digest,
    content_digest_matches,
)
from gi_common_reference.subdivisions.domain.policy import (  # noqa: E402
    SelectionProfile,
)
from gi_common_reference.subdivisions.infrastructure.policy_reader import (  # noqa: E402
    load_required_locales,
    load_selection_profile,
)

IMAGE = "postgres:16-alpine"
EXPECTED_CATALOGS: dict[str, dict[str, Any]] = {
    "locales": {
        "version": 2,
        "sha256": "sha256:040d142842a8e51c861da87c512f8b147f61f5b9320967cea0fc3c948da23dfc",
        "content_digest": "sha256:39fe0b00249a94214a95a182e9c4df24583f267a562b8676b00f9f189a94e3f7",
    },
    "regions": {
        "version": 1,
        "sha256": "sha256:2245433b697502c9806acc730915ec5c2deab1bdd0f346250b4c192e05f59aa4",
        "content_digest": "sha256:752b8bb7c7ebb80b788ba2fb1ff888ec482a5411fef732f26a3c7b1d600c8a4a",
    },
    "countries": {
        "version": 1,
        "sha256": "sha256:23b17e916b989daef50594b5a48dc60dd1b385c80072df42a2b9fb03320f1f12",
        "content_digest": "sha256:552e04c2ddf27196beb7df6c05c520ec38d8071c6eb5f72b6c1d45cc2dba3401",
    },
    "subdivisions": {
        "version": 1,
        "sha256": "sha256:904ee3e365128238f12269d7bb607198d14a75aab28096e342a8d16ca46985ec",
        "content_digest": "sha256:c0d42fa6058630d8474527bc2bbdb29f3986a93f0c384c19a20194996ff74386",
    },
}
EXPECTED_SUBDIVISIONS_SHA256 = str(EXPECTED_CATALOGS["subdivisions"]["sha256"])
EXPECTED_SUBDIVISIONS_DIGEST = str(EXPECTED_CATALOGS["subdivisions"]["content_digest"])
DEPENDENCIES = (
    ("locales", "gi_common_reference.locales.interfaces.cli"),
    ("regions", "gi_common_reference.regions.interfaces.cli"),
    ("countries", "gi_common_reference.countries.interfaces.cli"),
)
SUBDIVISIONS_CLI = "gi_common_reference.subdivisions.interfaces.cli"
TABLES = (
    "subdivision_snapshot",
    "subdivision",
    "subdivision_locale",
    "subdivision_alias",
    "subdivision_coverage",
    "subdivision_recoding",
)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def run(
    cmd: list[str],
    *,
    env: dict[str, str] | None = None,
    cwd: Path | None = None,
    timeout: int = 300,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        env=env,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )


def git_output(path: Path, *args: str) -> str | None:
    done = run(["git", "-C", str(path), *args], timeout=30)
    if done.returncode != 0:
        return None
    return done.stdout.strip()


def parse_pg_url(url: str) -> tuple[str, str, str, str, str]:
    parsed = urlsplit("postgresql://" + url.split("://", 1)[1])
    assert parsed.username is not None and parsed.password is not None
    assert parsed.hostname is not None and parsed.port is not None
    database = parsed.path.lstrip("/") or "postgres"
    return parsed.username, parsed.password, parsed.hostname, str(parsed.port), database


def postgres_url(user: str, password: str, host: str, port: str, database: str) -> str:
    return f"postgresql://{user}:{password}@{host}:{port}/{database}"


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def http_request(
    method: str, url: str, body: dict[str, Any] | None = None
) -> tuple[int, str, bytes]:
    headers = {}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            content_type = response.headers.get("content-type", "")
            return response.status, content_type, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.headers.get("content-type", ""), error.read()


def tables_state(url: str) -> dict[str, str]:
    state: dict[str, str] = {}
    with psycopg.connect(url) as conn:
        for table in TABLES:
            row = conn.execute(
                f"SELECT count(*), coalesce(md5(string_agg(t::text, '|' ORDER BY t::text)), '') "
                f"FROM reference.{table} t"
            ).fetchone()
            assert row is not None
            state[table] = f"{row[0]}:{row[1]}"
    return state


def db_counts(url: str) -> dict[str, Any]:
    with psycopg.connect(url) as conn:
        tables: dict[str, int] = {}
        for table in TABLES:
            row = conn.execute(f"SELECT count(*) FROM reference.{table}").fetchone()
            assert row is not None
            tables[table] = int(row[0])
        coverage = dict(
            conn.execute(
                "SELECT status, count(*) FROM reference.subdivision_coverage "
                "GROUP BY status ORDER BY status"
            ).fetchall()
        )
        subdivision_country = conn.execute(
            "SELECT count(DISTINCT country_id), count(*) FILTER (WHERE status = 'active') "
            "FROM reference.subdivision"
        ).fetchone()
        snapshot = conn.execute(
            "SELECT snapshot_version, content_digest, country_snapshot_version "
            "FROM reference.subdivision_snapshot ORDER BY snapshot_version"
        ).fetchall()
        return {
            "tables": tables,
            "coverage_statuses": {str(k): int(v) for k, v in coverage.items()},
            "subdivision_countries": int(subdivision_country[0]),
            "active_subdivisions": int(subdivision_country[1]),
            "snapshots": [
                {
                    "snapshot_version": int(row[0]),
                    "content_digest": row[1],
                    "country_snapshot_version": int(row[2]),
                }
                for row in snapshot
            ],
        }


def verify_snapshot(
    prep: Path, prep_commit: str | None
) -> tuple[dict[str, Any], dict[str, Path], dict[str, dict[str, Any]]]:
    index = json.loads((prep / "catalogs" / "index.json").read_text(encoding="utf-8"))
    entries: dict[str, dict[str, Any]] = {}
    paths: dict[str, Path] = {}
    index_checks: dict[str, Any] = {}
    for catalog in ("locales", "regions", "countries", "subdivisions"):
        candidates = index["catalogs"].get(catalog, [])
        assert candidates, f"falta {catalog} en catalogs/index.json"
        entry = max(candidates, key=lambda item: int(item["version"]))
        path = prep / entry["file"]
        assert path.is_file(), f"no existe {path}"
        actual_sha = "sha256:" + sha256_file(path)
        document = json.loads(path.read_text(encoding="utf-8"))
        actual_digest = content_digest(document)
        assert actual_sha == entry["sha256"], f"sha256 de {catalog} no coincide con index"
        assert actual_digest == entry["content_digest"], f"content_digest de {catalog} no coincide"
        expected = EXPECTED_CATALOGS[catalog]
        assert int(entry["version"]) == expected["version"], (
            f"versión de {catalog} inesperada: {entry['version']} != {expected['version']}"
        )
        assert actual_sha == expected["sha256"], f"sha256 de {catalog} no es el aprobado"
        assert actual_digest == expected["content_digest"], (
            f"content_digest de {catalog} no es el aprobado"
        )
        entries[catalog] = entry
        paths[catalog] = path
        index_checks[catalog] = {
            "version": int(entry["version"]),
            "file": entry["file"],
            "sha256": actual_sha,
            "content_digest": actual_digest,
            "index_matches": True,
        }

    sub_entry = entries["subdivisions"]
    sub_path = paths["subdivisions"]
    sub_doc = json.loads(sub_path.read_text(encoding="utf-8"))
    assert sub_entry["sha256"] == EXPECTED_SUBDIVISIONS_SHA256
    assert sub_doc["content_digest"] == EXPECTED_SUBDIVISIONS_DIGEST
    assert content_digest_matches(sub_doc)

    schema_path = ROOT / "contracts" / "subdivision-snapshot.v1.schema.json"
    packaged_schema_path = (
        ROOT
        / "src"
        / "gi_common_reference"
        / "subdivisions"
        / "infrastructure"
        / "subdivision-snapshot.v1.schema.json"
    )
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    assert schema == json.loads(packaged_schema_path.read_text(encoding="utf-8"))
    schema_errors = [
        {
            "path": list(error.path),
            "message": error.message,
        }
        for error in Draft202012Validator(schema).iter_errors(sub_doc)
    ]
    assert not schema_errors, f"schema inválido: {schema_errors[:3]}"

    countries_doc = json.loads(paths["countries"].read_text(encoding="utf-8"))
    locales_doc = json.loads(paths["locales"].read_text(encoding="utf-8"))
    country_alpha2 = {c["country_id"]: c["alpha2"] for c in countries_doc["countries"]}
    locale_by_id = {item["locale_id"]: item for item in locales_doc["locales"]}
    required_locales = load_required_locales()
    profile: SelectionProfile = load_selection_profile()
    assert sub_doc["selection_profile_version"] == profile.version == 1
    assert sub_doc["country_snapshot_version"] == entries["countries"]["version"] == 1

    subdivisions = sub_doc["subdivisions"]
    names = sub_doc["subdivision_names"]
    coverage = sub_doc["coverage"]
    assert len(subdivisions) == len({s["subdivision_id"] for s in subdivisions}) == 2767
    assert len(names) == len({(n["subdivision_id"], n["locale_id"]) for n in names}) == 5534
    assert len(sub_doc["subdivision_aliases"]) == 0
    assert len(sub_doc["recodings"]) == 0
    assert len(sub_doc["code_reassignments"]) == 0
    assert sub_doc["provenance"]["unresolved_conflicts"] == []
    assert {s["status"] for s in subdivisions} == {"active"}
    assert all(s["valid_to"] is None for s in subdivisions)
    assert all(s["successor_subdivision_ids"] == [] for s in subdivisions)
    assert all(n["name"].strip() == n["name"] and n["name"] for n in names)
    assert all(n["locale_id"] in locale_by_id for n in names)
    assert {
        locale_by_id[required.locale_id]["code"]: required.locale_id
        for required in required_locales.locales
    } == {
        "en": "1d806402-a823-4580-9f4d-958c6e5a5354",
        "es": "7d74e7f4-4dd7-4a85-a540-09d2393b9a91",
    }
    name_locale_ids = Counter(n["locale_id"] for n in names)
    assert name_locale_ids == {
        "1d806402-a823-4580-9f4d-958c6e5a5354": 2767,
        "7d74e7f4-4dd7-4a85-a540-09d2393b9a91": 2767,
    }

    coverage_by_country = {item["country_id"]: item for item in coverage}
    assert len(coverage) == len(coverage_by_country) == len(country_alpha2) == 249
    assert set(coverage_by_country) == set(country_alpha2)
    assert all(item["justification"].strip() for item in coverage)
    coverage_statuses = Counter(item["status"] for item in coverage)
    assert coverage_statuses == {"complete": 156, "not_applicable": 93}
    assert "pending" not in coverage_statuses
    subdivisions_by_country = Counter(s["country_id"] for s in subdivisions)
    for country_id, item in coverage_by_country.items():
        if item["status"] == "complete":
            assert subdivisions_by_country[country_id] > 0
        else:
            assert subdivisions_by_country[country_id] == 0
    assert {country_id for country_id in subdivisions_by_country} == {
        country_id
        for country_id, item in coverage_by_country.items()
        if item["status"] == "complete"
    }
    assert len(subdivisions_by_country) == 156
    assert all(s["country_id"] in country_alpha2 for s in subdivisions)
    assert all(s["iso_code"][:2] == country_alpha2[s["country_id"]] for s in subdivisions)
    assert len({s["iso_code"] for s in subdivisions}) == 2767
    for subdivision in subdivisions:
        included, excluded = profile.for_country(country_alpha2[subdivision["country_id"]])
        assert subdivision["category"] not in excluded
        assert subdivision["category"] in included
    assert all(n["subdivision_id"] in {s["subdivision_id"] for s in subdivisions} for n in names)

    override_codes = {item.alpha2 for item in profile.country_profiles}
    for code in ("AR", "US", "CA", "TW", "NA", "PR"):
        assert code in override_codes

    integrity = {
        "prep_git_commit": prep_commit,
        "index": index_checks,
        "subdivisions": {
            "snapshot_version": int(sub_doc["snapshot_version"]),
            "country_snapshot_version": int(sub_doc["country_snapshot_version"]),
            "selection_profile_version": int(sub_doc["selection_profile_version"]),
            "file_sha256": index_checks["subdivisions"]["sha256"],
            "declared_content_digest": sub_doc["content_digest"],
            "computed_content_digest": content_digest(sub_doc),
            "schema_valid": True,
            "counts": {
                "subdivisions": len(subdivisions),
                "names": len(names),
                "aliases": len(sub_doc["subdivision_aliases"]),
                "coverage": len(coverage),
                "recodings": len(sub_doc["recodings"]),
                "code_reassignments": len(sub_doc["code_reassignments"]),
            },
            "coverage_statuses": dict(sorted(coverage_statuses.items())),
            "covered_countries_with_subdivisions": len(subdivisions_by_country),
            "categories": dict(sorted(Counter(s["category"] for s in subdivisions).items())),
            "name_locales": {
                locale_by_id[locale_id]["code"]: count
                for locale_id, count in sorted(name_locale_ids.items())
            },
            "profile_overrides": sorted(item.alpha2 for item in profile.country_profiles),
            "unresolved_conflicts": 0,
        },
    }
    return integrity, paths, entries


def api_checks(
    base: str,
    snapshot: dict[str, Any],
    countries: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    country_by_alpha2 = {item["alpha2"]: item for item in countries["countries"]}
    sub_by_code = {item["iso_code"]: item for item in snapshot["subdivisions"]}
    names_by_id: dict[str, dict[str, str]] = {}
    for name in snapshot["subdivision_names"]:
        names_by_id.setdefault(name["subdivision_id"], {})[name["locale_id"]] = name["name"]
    en = "1d806402-a823-4580-9f4d-958c6e5a5354"
    es = "7d74e7f4-4dd7-4a85-a540-09d2393b9a91"
    fr = "b8756f67-cbc0-4499-b3b6-453605c505b2"
    ar_id = country_by_alpha2["AR"]["country_id"]
    pr_id = country_by_alpha2["PR"]["country_id"]
    aq_id = country_by_alpha2["AQ"]["country_id"]
    us_id = country_by_alpha2["US"]["country_id"]
    tw_id = country_by_alpha2["TW"]["country_id"]
    na_id = country_by_alpha2["NA"]["country_id"]
    ar_codes = sorted(
        item["iso_code"] for item in snapshot["subdivisions"] if item["country_id"] == ar_id
    )
    tw_codes = sorted(
        item["iso_code"] for item in snapshot["subdivisions"] if item["country_id"] == tw_id
    )
    ar_b = sub_by_code["AR-B"]
    ar_b_names = names_by_id[ar_b["subdivision_id"]]

    checks: list[dict[str, Any]] = []
    transcripts: list[dict[str, Any]] = []

    def check(
        name: str,
        path: str,
        expect: Any,
        *,
        method: str = "GET",
        body: dict[str, Any] | None = None,
    ) -> None:
        status, media, raw = http_request(method, base + path, body)
        parsed: Any
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except Exception:
            parsed = None
        try:
            passed = bool(expect(status, media, raw, parsed))
        except Exception as error:  # noqa: BLE001 - una respuesta inesperada es FAIL
            passed = False
            parsed = {"exception": type(error).__name__, "message": str(error)}
        checks.append(
            {
                "check": name,
                "method": method,
                "path": path,
                "status": status,
                "pass": passed,
            }
        )
        transcript: dict[str, Any] = {
            "check": name,
            "method": method,
            "path": path,
            "status": status,
            "content_type": media,
            "pass": passed,
        }
        if len(raw) <= 4000:
            transcript["response"] = parsed
        else:
            transcript["response_summary"] = {
                "bytes": len(raw),
                "data_length": len(parsed.get("data", []))
                if isinstance(parsed, dict) and isinstance(parsed.get("data"), list)
                else None,
                "pagination": parsed.get("pagination") if isinstance(parsed, dict) else None,
            }
        transcripts.append(transcript)

    check(
        "listado mundial paginado",
        "/v1/subdivisions?limit=100",
        lambda s, m, b, p: (
            s == 200
            and p["snapshot_version"] == 1
            and p["pagination"]["total"] == 2767
            and p["pagination"]["limit"] == 100
            and p["pagination"]["has_more"] is True
            and len(p["data"]) == 100
        ),
    )
    check(
        "AR: 24 subdivisiones y cobertura complete",
        f"/v1/subdivisions?country_id={ar_id}&limit=100",
        lambda s, m, b, p: (
            s == 200
            and sorted(item["iso_code"] for item in p["data"]) == ar_codes
            and p["coverage"]["status"] == "complete"
        ),
    )
    check(
        "PR: vacío y not_applicable",
        f"/v1/subdivisions?country_id={pr_id}",
        lambda s, m, b, p: (
            s == 200 and p["data"] == [] and p["coverage"]["status"] == "not_applicable"
        ),
    )
    check(
        "AQ: vacío y not_applicable",
        f"/v1/subdivisions?country_id={aq_id}",
        lambda s, m, b, p: (
            s == 200 and p["data"] == [] and p["coverage"]["status"] == "not_applicable"
        ),
    )
    check(
        "US: 57 subdivisiones y cobertura complete",
        f"/v1/subdivisions?country_id={us_id}&limit=100",
        lambda s, m, b, p: (
            s == 200 and len(p["data"]) == 57 and p["coverage"]["status"] == "complete"
        ),
    )
    check(
        "TW: 6 subdivisiones y cobertura complete",
        f"/v1/subdivisions?country_id={tw_id}&limit=100",
        lambda s, m, b, p: (
            s == 200
            and sorted(item["iso_code"] for item in p["data"]) == tw_codes
            and len(tw_codes) == 6
            and p["coverage"]["status"] == "complete"
        ),
    )
    check(
        "NA: 14 subdivisiones y cobertura complete",
        f"/v1/subdivisions?country_id={na_id}&limit=100",
        lambda s, m, b, p: (
            s == 200 and len(p["data"]) == 14 and p["coverage"]["status"] == "complete"
        ),
    )
    check(
        "búsqueda 'cordoba' sin acento homónimos AR-X y ES-CO",
        "/v1/subdivisions?q=cordoba&limit=100",
        lambda s, m, b, p: (
            s == 200
            and {"AR-X", "ES-CO"} <= {item["iso_code"] for item in p["data"]}
            and {"AR", "ES"} <= {item["country_alpha2"] for item in p["data"]}
        ),
    )
    check(
        "búsqueda por código 'ar-b'",
        "/v1/subdivisions?q=ar-b",
        lambda s, m, b, p: s == 200 and p["data"] and p["data"][0]["iso_code"] == "AR-B",
    )
    check(
        "detalle AR-B con locale es",
        f"/v1/subdivisions/{ar_b['subdivision_id']}?locale_id={es}",
        lambda s, m, b, p: (
            s == 200
            and p["data"]["subdivision_id"] == ar_b["subdivision_id"]
            and p["data"]["name"] == ar_b_names[es]
            and p["data"]["name_locale_code"] == "es"
            and p["data"]["name_is_fallback"] is False
            and p["data"]["country_alpha2"] == "AR"
        ),
    )
    check(
        "detalle AR-B con locale fr: fallback a en",
        f"/v1/subdivisions/{ar_b['subdivision_id']}?locale_id={fr}",
        lambda s, m, b, p: (
            s == 200
            and p["data"]["name"] == ar_b_names[en]
            and p["data"]["name_locale_id"] == en
            and p["data"]["name_locale_code"] == "en"
            and p["data"]["name_is_fallback"] is True
        ),
    )
    check(
        "resolve ar-b insensible a mayúsculas",
        "/v1/subdivisions/resolve?code=ar-b",
        lambda s, m, b, p: (
            s == 200
            and p["data"]["subdivision_id"] == ar_b["subdivision_id"]
            and p["data"]["iso_code"] == "AR-B"
            and p["data"]["name"] == ar_b_names[en]
        ),
    )
    check(
        "cobertura vigente AR",
        f"/v1/subdivisions/coverage?country_id={ar_id}",
        lambda s, m, b, p: (
            s == 200 and p["snapshot_version"] == 1 and p["data"]["status"] == "complete"
        ),
    )
    check(
        "cobertura histórica AR snapshot_version=1",
        f"/v1/subdivisions/coverage?country_id={ar_id}&snapshot_version=1",
        lambda s, m, b, p: (
            s == 200 and p["snapshot_version"] == 1 and p["data"]["status"] == "complete"
        ),
    )
    check(
        "cobertura histórica PR not_applicable",
        f"/v1/subdivisions/coverage?country_id={pr_id}&snapshot_version=1",
        lambda s, m, b, p: (
            s == 200 and p["snapshot_version"] == 1 and p["data"]["status"] == "not_applicable"
        ),
    )
    check(
        "cobertura versión inexistente -> 404",
        f"/v1/subdivisions/coverage?country_id={ar_id}&snapshot_version=2",
        lambda s, m, b, p: s == 404 and p["error"]["code"] == "snapshot_version_not_found",
    )
    check(
        "cobertura versión inválida -> 422",
        f"/v1/subdivisions/coverage?country_id={ar_id}&snapshot_version=0",
        lambda s, m, b, p: s == 422 and p["error"]["code"] == "invalid_snapshot_version",
    )
    check(
        "detalle inexistente -> 404",
        "/v1/subdivisions/00000000-0000-0000-0000-000000000000",
        lambda s, m, b, p: s == 404 and p["error"]["code"] == "subdivision_not_found",
    )
    check(
        "escritura POST -> 405",
        "/v1/subdivisions",
        lambda s, m, b, p: s == 405,
        method="POST",
        body={},
    )
    return checks, transcripts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--prep",
        type=Path,
        required=True,
        help="ruta de solo lectura al checkout/export de PREP con catalogs/index.json",
    )
    parser.add_argument(
        "--prep-commit",
        default=None,
        help="commit de PREP del que proviene el snapshot (opcional, para la evidencia)",
    )
    parser.add_argument(
        "--evidence-dir",
        type=Path,
        default=EVIDENCE,
        help="directorio de salida de la evidencia",
    )
    args = parser.parse_args()
    prep = args.prep.resolve()
    evidence = args.evidence_dir.resolve()
    evidence.mkdir(parents=True, exist_ok=True)
    for name in (
        "01-environment.txt",
        "02-integrity.json",
        "03-commands.json",
        "04-results.json",
        "05-http-transcripts.json",
        "06-manifest-sha256.txt",
    ):
        (evidence / name).unlink(missing_ok=True)

    integrity, paths, entries = verify_snapshot(prep, args.prep_commit)
    (evidence / "02-integrity.json").write_text(
        json.dumps(integrity, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    sub_doc = json.loads(paths["subdivisions"].read_text(encoding="utf-8"))
    countries_doc = json.loads(paths["countries"].read_text(encoding="utf-8"))

    base_env = {
        **os.environ,
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONUTF8": "1",
        "PYTHONPATH": str(ROOT / "src"),
    }
    commands: list[dict[str, Any]] = []
    results: list[dict[str, Any]] = []

    def record(
        name: str,
        cmd: list[str],
        done: subprocess.CompletedProcess[str],
        *,
        pass_condition: bool,
        output_transform: Any = None,
    ) -> None:
        output = (done.stdout + done.stderr).strip()
        entry: dict[str, Any] = {
            "name": name,
            "command": cmd,
            "exit": done.returncode,
            "pass": bool(pass_condition),
        }
        if output_transform is not None:
            entry["output_summary"] = output_transform(output)
        else:
            entry["output"] = output
        commands.append(entry)
        results.append(
            {
                "name": name,
                "exit": done.returncode,
                "pass": bool(pass_condition),
                "detail": entry.get("output_summary", entry.get("output", ""))[:400],
            }
        )

    ok = True
    container = PostgresContainer(IMAGE, driver=None)
    with container as pg:
        raw_url = pg.get_connection_url()
        admin_user, admin_password, host, port, admin_db = parse_pg_url(raw_url)
        reader_password = secrets.token_hex(16)
        loader_password = secrets.token_hex(16)
        with psycopg.connect(raw_url, autocommit=True) as conn:
            conn.execute(
                sql.SQL("CREATE ROLE reference_reader LOGIN PASSWORD {}").format(
                    sql.Literal(reader_password)
                )
            )
            conn.execute(
                sql.SQL("CREATE ROLE reference_loader LOGIN PASSWORD {}").format(
                    sql.Literal(loader_password)
                )
            )
        admin_url = postgres_url(admin_user, admin_password, host, port, admin_db)
        loader_url = postgres_url("reference_loader", loader_password, host, port, admin_db)
        reader_url = postgres_url("reference_reader", reader_password, host, port, admin_db)

        migrate = run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=ROOT,
            env={**base_env, "REFERENCE_MIGRATION_DATABASE_URL": admin_url},
        )
        migrate_ok = migrate.returncode == 0
        ok &= migrate_ok
        record(
            "alembic upgrade head",
            ["python", "-m", "alembic", "upgrade", "head"],
            migrate,
            pass_condition=migrate_ok,
        )

        loader_env = {**base_env, "REFERENCE_DATABASE_URL": loader_url}
        for catalog, module in DEPENDENCIES:
            done = run(
                [sys.executable, "-m", module, "incorporate", str(paths[catalog])],
                cwd=ROOT,
                env=loader_env,
            )
            expected = "INCORPORADO"
            passed = done.returncode == 0 and expected in (done.stdout + done.stderr)
            ok &= passed
            record(
                f"incorporate {catalog} v{entries[catalog]['version']}",
                ["python", "-m", module, "incorporate", entries[catalog]["file"]],
                done,
                pass_condition=passed,
            )

        diff_run = run(
            [sys.executable, "-m", SUBDIVISIONS_CLI, "diff", str(paths["subdivisions"])],
            cwd=ROOT,
            env=loader_env,
            timeout=600,
        )
        diff_output = (diff_run.stdout + diff_run.stderr).strip()

        def summarize_diff(output: str) -> dict[str, Any]:
            lines = output.splitlines()
            counts: Counter[str] = Counter()
            for line in lines[1:]:
                text = line.strip()
                if text.startswith("+ subdivisión"):
                    counts["new_subdivisions"] += 1
                elif text.startswith("+ nombre"):
                    counts["new_names"] += 1
                elif text.startswith("+ cobertura"):
                    counts["new_coverage"] += 1
                elif text.startswith("~ recodificación"):
                    counts["recodings"] += 1
                elif text:
                    counts["other"] += 1
            return {
                "header": lines[0] if lines else "",
                "counts": dict(counts),
                "full_output_sha256": sha256_text(output),
            }

        diff_summary = summarize_diff(diff_output)
        diff_ok = (
            diff_run.returncode == 0
            and diff_output.startswith("DIFF snapshot_version=1: 8550 cambio(s)")
            and diff_summary["counts"]
            == {"new_subdivisions": 2767, "new_names": 5534, "new_coverage": 249}
        )
        ok &= diff_ok
        commands.append(
            {
                "name": "diff subdivisions v1",
                "command": [
                    "python",
                    "-m",
                    SUBDIVISIONS_CLI,
                    "diff",
                    entries["subdivisions"]["file"],
                ],
                "exit": diff_run.returncode,
                "pass": diff_ok,
                "output_summary": diff_summary,
            }
        )
        results.append(
            {
                "name": "diff subdivisions v1",
                "exit": diff_run.returncode,
                "pass": diff_ok,
                "detail": diff_summary,
            }
        )

        state_before_inc = tables_state(admin_url)
        inc = run(
            [sys.executable, "-m", SUBDIVISIONS_CLI, "incorporate", str(paths["subdivisions"])],
            cwd=ROOT,
            env=loader_env,
            timeout=600,
        )
        inc_output = (inc.stdout + inc.stderr).strip()
        inc_ok = (
            inc.returncode == 0
            and "INCORPORADO snapshot_version=1" in inc_output
            and "2767 subdivisiones nuevas" in inc_output
            and "249 coberturas" in inc_output
            and state_before_inc != tables_state(admin_url)  # se incorporó algo
        )
        ok &= inc_ok
        record(
            "incorporate subdivisions v1",
            ["python", "-m", SUBDIVISIONS_CLI, "incorporate", entries["subdivisions"]["file"]],
            inc,
            pass_condition=inc_ok,
        )
        state_after_inc = tables_state(admin_url)
        counts_after_inc = db_counts(admin_url)
        db_ok = (
            counts_after_inc["tables"]
            == {
                "subdivision_snapshot": 1,
                "subdivision": 2767,
                "subdivision_locale": 5534,
                "subdivision_alias": 0,
                "subdivision_coverage": 249,
                "subdivision_recoding": 0,
            }
            and counts_after_inc["coverage_statuses"] == {"complete": 156, "not_applicable": 93}
            and counts_after_inc["subdivision_countries"] == 156
            and counts_after_inc["active_subdivisions"] == 2767
            and counts_after_inc["snapshots"]
            == [
                {
                    "snapshot_version": 1,
                    "content_digest": EXPECTED_SUBDIVISIONS_DIGEST,
                    "country_snapshot_version": 1,
                }
            ]
        )
        ok &= db_ok
        results.append(
            {
                "name": "estado persistido tras incorporar",
                "pass": db_ok,
                "detail": counts_after_inc,
            }
        )

        noop = run(
            [sys.executable, "-m", SUBDIVISIONS_CLI, "incorporate", str(paths["subdivisions"])],
            cwd=ROOT,
            env=loader_env,
            timeout=600,
        )
        noop_output = (noop.stdout + noop.stderr).strip()
        state_after_noop = tables_state(admin_url)
        noop_ok = (
            noop.returncode == 0
            and "NO-OP snapshot_version=1" in noop_output
            and state_after_noop == state_after_inc
        )
        ok &= noop_ok
        record(
            "segunda incorporación subdivisions v1 (NO-OP)",
            ["python", "-m", SUBDIVISIONS_CLI, "incorporate", entries["subdivisions"]["file"]],
            noop,
            pass_condition=noop_ok,
        )
        results.append(
            {
                "name": "estado persistido idéntico tras NO-OP",
                "pass": state_after_noop == state_after_inc,
                "detail": {"tables": state_after_noop},
            }
        )

        diff_noop = run(
            [sys.executable, "-m", SUBDIVISIONS_CLI, "diff", str(paths["subdivisions"])],
            cwd=ROOT,
            env=loader_env,
            timeout=600,
        )
        diff_noop_output = (diff_noop.stdout + diff_noop.stderr).strip()
        diff_noop_ok = diff_noop.returncode == 0 and "NO-OP snapshot_version=1" in diff_noop_output
        ok &= diff_noop_ok
        record(
            "diff subdivisions v1 ya incorporado (NO-OP)",
            ["python", "-m", SUBDIVISIONS_CLI, "diff", entries["subdivisions"]["file"]],
            diff_noop,
            pass_condition=diff_noop_ok,
        )

        invalid_doc = json.loads(paths["subdivisions"].read_text(encoding="utf-8"))
        invalid_doc["snapshot_version"] = 2
        invalid_doc["subdivisions"][0]["category"] = "department"
        invalid_doc["content_digest"] = content_digest(invalid_doc)
        assert content_digest_matches(invalid_doc)
        with tempfile.TemporaryDirectory() as temp_dir:
            invalid_path = Path(temp_dir) / "invalid-subdivision-snapshot.json"
            invalid_path.write_text(
                json.dumps(invalid_doc, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            state_before_invalid = tables_state(admin_url)
            rejected = run(
                [sys.executable, "-m", SUBDIVISIONS_CLI, "incorporate", str(invalid_path)],
                cwd=ROOT,
                env=loader_env,
                timeout=600,
            )
            state_after_invalid = tables_state(admin_url)
        rejected_output = (rejected.stdout + rejected.stderr).strip()
        rejected_ok = (
            rejected.returncode == 1
            and "RECHAZADO" in rejected_output
            and "CA-4" in rejected_output
            and "department" in rejected_output
            and "excluida por el perfil" in rejected_output
            and state_before_invalid
            and state_before_invalid == state_after_invalid
        )
        ok &= rejected_ok
        record(
            "snapshot inválido rechazado atómicamente",
            [
                "python",
                "-m",
                SUBDIVISIONS_CLI,
                "incorporate",
                "<snapshot inválido: snapshot_version=2, categoría department>",
            ],
            rejected,
            pass_condition=rejected_ok,
        )
        results.append(
            {
                "name": "estado persistido idéntico tras rechazo",
                "pass": state_before_invalid == state_after_invalid,
                "detail": {"tables": state_after_invalid},
            }
        )

        server_log = tempfile.TemporaryFile()
        api_port = free_port()
        server = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "--factory",
                "gi_common_reference.app:app_from_environment",
                "--host",
                "127.0.0.1",
                "--port",
                str(api_port),
            ],
            cwd=ROOT,
            env={
                **base_env,
                "REFERENCE_READER_DATABASE_URL": reader_url,
            },
            stdout=server_log,
            stderr=subprocess.STDOUT,
        )
        base = f"http://127.0.0.1:{api_port}"
        try:
            ready = False
            deadline = time.monotonic() + 45
            while time.monotonic() < deadline:
                if server.poll() is not None:
                    break
                try:
                    status, _, _ = http_request("GET", base + "/v1/subdivisions?limit=1")
                    if status == 200:
                        ready = True
                        break
                except OSError:
                    pass
                time.sleep(0.5)
            if not ready:
                raise RuntimeError("uvicorn no quedó listo para las consultas")
            checks, transcripts = api_checks(base, sub_doc, countries_doc)
        finally:
            server.terminate()
            try:
                server.wait(timeout=15)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=15)
            server_log.close()

    api_ok = bool(checks) and all(item["pass"] for item in checks)
    ok &= api_ok
    results.append(
        {
            "name": "consultas API reales",
            "pass": api_ok,
            "detail": {
                "total": len(checks),
                "passed": sum(1 for item in checks if item["pass"]),
                "failed": [item for item in checks if not item["pass"]],
            },
        }
    )

    (evidence / "03-commands.json").write_text(
        json.dumps(commands, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    (evidence / "04-results.json").write_text(
        json.dumps({"pass": bool(ok), "results": results}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    (evidence / "05-http-transcripts.json").write_text(
        json.dumps(
            {"pass": api_ok, "checks": checks, "transcripts": transcripts},
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    git_head = git_output(ROOT, "rev-parse", "HEAD") or "desconocido"
    git_branch = git_output(ROOT, "branch", "--show-current") or "desconocida"
    pip_list = run([sys.executable, "-m", "pip", "list", "--format=freeze"])
    wanted = ("fastapi", "psycopg", "pydantic", "pytest", "alembic", "uvicorn", "testcontainers")
    pinned = [
        line
        for line in pip_list.stdout.splitlines()
        if line.split("==")[0].lower().replace("_", "-") in wanted
    ]
    prep_display = str(prep).replace(str(Path.home()), "~")
    prep_git_head = git_output(prep, "rev-parse", "HEAD")
    environment_lines = [
        "# Aceptación de incorporación real de Administrative Subdivisions PREP v1",
        f"python: {platform.python_version()} ({platform.system()})",
        f"git HEAD REFERENCE al ejecutar (luego se commitea este runner/evidencia): {git_head}",
        f"git rama REFERENCE: {git_branch}",
        f"PREP path (solo lectura): {prep_display}",
        f"PREP commit de origen declarado (--prep-commit, metadato no verificado por git): "
        f"{args.prep_commit or 'NO DECLARADO'}",
        f"PREP git HEAD del path: {prep_git_head or 'no aplica (export sin .git)'}",
        f"runner SHA-256: {sha256_file(Path(__file__).resolve())}",
        "base de datos: postgres:16-alpine (testcontainers, descartable, solo 127.0.0.1)",
        "roles: reference_reader (SELECT), reference_loader (escritura mínima)",
        "paquetes:",
        *(f"  {line}" for line in sorted(pinned)),
        f"resultado global: {'PASS' if ok else 'FAIL'}",
    ]
    (evidence / "01-environment.txt").write_text(
        "\n".join(environment_lines) + "\n", encoding="utf-8", newline="\n"
    )
    files = sorted(
        name
        for name in (
            "01-environment.txt",
            "02-integrity.json",
            "03-commands.json",
            "04-results.json",
            "05-http-transcripts.json",
        )
        if (evidence / name).is_file()
    )
    manifest = "\n".join(f"{sha256_file(evidence / name)}  {name}" for name in files)
    (evidence / "06-manifest-sha256.txt").write_text(
        manifest + "\n", encoding="utf-8", newline="\n"
    )
    print(manifest)
    print(f"RESULTADO: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
