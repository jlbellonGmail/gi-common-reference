"""Integración Postgres 16: incorporación, atomicidad, identidad y constraints (spec 009)."""

import copy
import uuid
from typing import Any

import psycopg
import pytest
from psycopg import errors
from psycopg.conninfo import make_conninfo

from gi_common_reference.bootstrap import (
    postgres_country_repository,
    postgres_region_repository,
    postgres_repository,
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
from gi_common_reference.subdivisions.infrastructure.postgres_reader import (
    PostgresSubdivisionReader,
)
from tests.fixtures import countries as countries_fx
from tests.fixtures import subdivisions as fx
from tests.fixtures.countries import FLAGS_DIR, regions_snapshot
from tests.fixtures.countries import POLICY as COUNTRY_POLICY
from tests.fixtures.regions import locale_snapshot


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


def fingerprint(url: str) -> dict[str, str]:
    tables = (
        "subdivision_snapshot",
        "subdivision",
        "subdivision_locale",
        "subdivision_alias",
        "subdivision_coverage",
        "subdivision_recoding",
    )
    with psycopg.connect(url) as conn:
        found: dict[str, str] = {}
        for table in tables:
            row = conn.execute(
                f"SELECT count(*), coalesce(md5(string_agg(t::text, '|' ORDER BY t::text)), '') "
                f"FROM reference.{table} t"
            ).fetchone()
            assert row is not None
            found[table] = f"{row[0]}:{row[1]}"
        return found


def test_v1_is_idempotent_v2_keeps_identities_and_invalid_is_atomic(
    database_url: str,
) -> None:
    seed(database_url)
    repo = postgres_subdivision_repository(database_url)
    policy = subdivision_required_locales()
    profile = subdivision_selection_profile()

    first = incorporate_snapshot(fx.snapshot_v1(), repo, policy, profile)
    assert first.outcome is Outcome.INCORPORATED, first.violations
    assert first.new_subdivisions == len(fx.DEFAULT_KEYS)
    assert first.coverage == 8
    after_v1 = fingerprint(database_url)

    again = incorporate_snapshot(fx.snapshot_v1(), repo, policy, profile)
    assert again.outcome is Outcome.NOOP
    assert fingerprint(database_url) == after_v1

    second = incorporate_snapshot(fx.snapshot_v2(), repo, policy, profile)
    assert second.outcome is Outcome.INCORPORATED, second.violations
    with psycopg.connect(database_url) as conn:
        retired = conn.execute(
            "SELECT status, valid_from::text, valid_to::text, successor_subdivision_ids::text[], "
            "first_snapshot_version, last_changed_snapshot_version "
            "FROM reference.subdivision WHERE subdivision_id = %s::uuid",
            [fx.subdivision_id("ar-j")],
        ).fetchone()
        assert retired == (
            "inactive",
            "2020-01-01",
            "2026-01-01",
            [fx.subdivision_id("ar-sf")],
            1,
            2,
        )
        new_row = conn.execute(
            "SELECT iso_code, first_snapshot_version FROM reference.subdivision "
            "WHERE subdivision_id = %s::uuid",
            [fx.subdivision_id("us-dc")],
        ).fetchone()
        assert new_row == ("US-DC", 2)
        name = conn.execute(
            "SELECT name FROM reference.subdivision_locale WHERE subdivision_id = %s::uuid "
            "AND locale_id = %s::uuid",
            [fx.subdivision_id("ar-c"), fx.ES],
        ).fetchone()
        assert name == ("Córdoba (provincia)",)
        alias = conn.execute(
            "SELECT alias FROM reference.subdivision_alias WHERE subdivision_id = %s::uuid "
            "AND normalized_alias = 'cordoba capital'",
            [fx.subdivision_id("ar-c")],
        ).fetchone()
        assert alias == ("Córdoba Capital",)
        assert conn.execute(
            "SELECT count(*) FROM reference.subdivision WHERE status = 'inactive'"
        ).fetchone() == (1,)

    before_invalid = fingerprint(database_url)
    invalid = copy.deepcopy(fx.snapshot_v2())
    invalid["snapshot_version"] = 3
    invalid["subdivisions"][0]["category"] = "department"
    invalid = fx.seal(invalid)
    rejected = incorporate_snapshot(invalid, repo, policy, profile)
    assert rejected.outcome is Outcome.REJECTED
    assert any(v.rule == "CA-4" for v in rejected.violations)
    assert fingerprint(database_url) == before_invalid

    stale = copy.deepcopy(fx.snapshot_v1())
    stale["content_digest"] = "sha256:" + "0" * 64
    bad = incorporate_snapshot(stale, repo, policy, profile)
    assert bad.outcome is Outcome.REJECTED
    assert fingerprint(database_url) == before_invalid


def test_search_tie_break_uses_effective_locale_name(database_url: str) -> None:
    seed(database_url)
    document = copy.deepcopy(fx.snapshot_v1())
    ids = {
        "one": str(uuid.uuid5(fx.NAMESPACE, "subdivision:tie-one")),
        "two": str(uuid.uuid5(fx.NAMESPACE, "subdivision:tie-two")),
    }
    for key, iso, name_en, name_es in (
        ("one", "AR-X1", "Alpha Uno", "Alfa"),
        ("two", "AR-X2", "Alpha Dos", "Zulu"),
    ):
        document["subdivisions"].append(
            {
                "subdivision_id": ids[key],
                "country_id": countries_fx.country_id("AR"),
                "iso_code": iso,
                "category": "province",
                "status": "active",
                "valid_from": "2026-01-01",
                "valid_to": None,
                "successor_subdivision_ids": [],
            }
        )
        document["subdivision_names"] += [
            {"subdivision_id": ids[key], "locale_id": fx.EN, "name": name_en},
            {"subdivision_id": ids[key], "locale_id": fx.ES, "name": name_es},
        ]
    result = incorporate_snapshot(
        fx.seal(document),
        postgres_subdivision_repository(database_url),
        subdivision_required_locales(),
        subdivision_selection_profile(),
    )
    assert result.outcome is Outcome.INCORPORATED, result.violations
    reader = PostgresSubdivisionReader(database_url)
    with reader.session() as session:
        english, _ = session.search_subdivisions(
            country_id=countries_fx.country_id("AR"),
            status="active",
            category=None,
            locale_ids=(fx.EN, fx.ES),
            search="alpha",
            limit=20,
            offset=0,
        )
        spanish, _ = session.search_subdivisions(
            country_id=countries_fx.country_id("AR"),
            status="active",
            category=None,
            locale_ids=(fx.ES, fx.EN),
            search="alpha",
            limit=20,
            offset=0,
        )
    assert [item.record.iso_code for item in english] == ["AR-X2", "AR-X1"]
    assert [item.record.iso_code for item in spanish] == ["AR-X1", "AR-X2"]


def test_recode_preserves_identity_and_old_code_is_not_resolved(database_url: str) -> None:
    seed(database_url)
    repo = postgres_subdivision_repository(database_url)
    policy = subdivision_required_locales()
    profile = subdivision_selection_profile()
    for document in (fx.snapshot_v1(), fx.snapshot_v2()):
        result = incorporate_snapshot(document, repo, policy, profile)
        assert result.outcome is Outcome.INCORPORATED, result.violations
    v3 = copy.deepcopy(fx.snapshot_v2())
    v3["snapshot_version"] = 3
    for item in v3["subdivisions"]:
        if item["subdivision_id"] == fx.subdivision_id("us-ca"):
            item["iso_code"] = "US-CF"
    v3["recodings"] = [
        {
            "subdivision_id": fx.subdivision_id("us-ca"),
            "previous": {"iso_code": "US-CA"},
            "new": {"iso_code": "US-CF"},
            "provenance": fx.recoding_provenance("US-CA → US-CF"),
        }
    ]
    done = incorporate_snapshot(fx.seal(v3), repo, policy, profile)
    assert done.outcome is Outcome.INCORPORATED, done.violations
    assert done.recodings == 1
    with psycopg.connect(database_url) as conn:
        row = conn.execute(
            "SELECT iso_code, codes_snapshot_version FROM reference.subdivision "
            "WHERE subdivision_id = %s::uuid",
            [fx.subdivision_id("us-ca")],
        ).fetchone()
        assert row == ("US-CF", 3)
        trace = conn.execute(
            "SELECT previous_iso_code, new_iso_code FROM reference.subdivision_recoding "
            "WHERE subdivision_id = %s::uuid AND snapshot_version = 3",
            [fx.subdivision_id("us-ca")],
        ).fetchone()
        assert trace == ("US-CA", "US-CF")
    reader = PostgresSubdivisionReader(database_url)
    with reader.session() as session:
        assert session.subdivision_by_code("US-CA", ()) is None
        found = session.subdivision_by_code("US-CF", ())
        assert found is not None and found.record.subdivision_id == fx.subdivision_id("us-ca")


def test_database_rejects_successor_cycle_and_country_change(database_url: str) -> None:
    seed(database_url)
    with psycopg.connect(database_url) as conn:
        conn.execute(
            "INSERT INTO reference.subdivision_snapshot (snapshot_version, content_digest, "
            "locale_snapshot_version, country_snapshot_version, "
            "country_current_snapshot_version, required_locales_version, "
            "selection_profile_version, provenance, artifact) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb)",
            _snapshot_row(),
        )
        insert_sql = (
            "INSERT INTO reference.subdivision (subdivision_id, country_id, iso_code, category, "
            "status, valid_from, valid_to, successor_subdivision_ids, first_snapshot_version, "
            "codes_snapshot_version, last_changed_snapshot_version) "
            "VALUES (%s::uuid, %s::uuid, %s, %s, %s, %s::date, %s::date, %s::uuid[], 1, 1, 1)"
        )
        first, second = str(uuid.uuid4()), str(uuid.uuid4())
        with pytest.raises(errors.CheckViolation):
            with conn.transaction():
                conn.execute(
                    insert_sql,
                    [
                        first,
                        countries_fx.country_id("AR"),
                        "AR-Q",
                        "province",
                        "inactive",
                        "2026-01-01",
                        "2027-01-01",
                        [second],
                    ],
                )
                conn.execute(
                    insert_sql,
                    [
                        second,
                        countries_fx.country_id("AR"),
                        "AR-R",
                        "province",
                        "inactive",
                        "2026-01-01",
                        "2027-01-01",
                        [first],
                    ],
                )
                conn.execute("SET CONSTRAINTS ALL IMMEDIATE")
        conn.execute(
            insert_sql,
            [
                first,
                countries_fx.country_id("AR"),
                "AR-Q",
                "province",
                "active",
                "2026-01-01",
                None,
                [],
            ],
        )
        with pytest.raises(errors.RestrictViolation):
            with conn.transaction():
                conn.execute(
                    "UPDATE reference.subdivision SET country_id = %s::uuid "
                    "WHERE subdivision_id = %s::uuid",
                    [countries_fx.country_id("US"), first],
                )


def _snapshot_row(version: int = 1) -> tuple[Any, ...]:
    return (
        version,
        "sha256:" + "0" * 64,
        1,
        1,
        1,
        1,
        1,
        "{}",
        "{}",
    )


def test_database_constraints_and_privileges_protect_invariants(database_url: str) -> None:
    seed(database_url)
    with psycopg.connect(database_url) as conn:
        conn.execute(
            "INSERT INTO reference.subdivision_snapshot (snapshot_version, content_digest, "
            "locale_snapshot_version, country_snapshot_version, "
            "country_current_snapshot_version, required_locales_version, "
            "selection_profile_version, provenance, artifact) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb)",
            _snapshot_row(),
        )
        insert_sql = (
            "INSERT INTO reference.subdivision (subdivision_id, country_id, iso_code, category, "
            "status, valid_from, valid_to, successor_subdivision_ids, first_snapshot_version, "
            "codes_snapshot_version, last_changed_snapshot_version) "
            "VALUES (%s::uuid, %s::uuid, %s, %s, %s, %s::date, %s::date, %s::uuid[], 1, 1, 1)"
        )
        base: tuple[Any, ...] = (
            str(uuid.uuid4()),
            countries_fx.country_id("AR"),
            "AR-Z",
            "province",
            "active",
            "2026-01-01",
            None,
            [],
        )
        conn.execute(insert_sql, base)
        conn.execute(
            "INSERT INTO reference.subdivision_locale (subdivision_id, locale_id, name, "
            "name_normalized) VALUES (%s::uuid, %s::uuid, 'Zona', 'zona')",
            [base[0], fx.EN],
        )

    def reject(statement: str, params: list[Any], kind: type[errors.Error]) -> None:
        with psycopg.connect(database_url) as conn:
            with pytest.raises(kind):
                with conn.transaction():
                    conn.execute(statement, params)
                    conn.execute("SET CONSTRAINTS ALL IMMEDIATE")

    insert_sql = (
        "INSERT INTO reference.subdivision (subdivision_id, country_id, iso_code, category, "
        "status, valid_from, valid_to, successor_subdivision_ids, first_snapshot_version, "
        "codes_snapshot_version, last_changed_snapshot_version) "
        "VALUES (%s::uuid, %s::uuid, %s, %s, %s, %s::date, %s::date, %s::uuid[], 1, 1, 1)"
    )
    reject(
        insert_sql,
        [
            str(uuid.uuid4()),
            countries_fx.country_id("AR"),
            "ar-x",
            "province",
            "active",
            "2026-01-01",
            None,
            [],
        ],
        errors.CheckViolation,
    )
    reject(
        insert_sql,
        [
            str(uuid.uuid4()),
            countries_fx.country_id("AR"),
            "AR-Y",
            "",
            "active",
            "2026-01-01",
            None,
            [],
        ],
        errors.CheckViolation,
    )
    reject(
        insert_sql,
        [
            str(uuid.uuid4()),
            countries_fx.country_id("AR"),
            "AR-X",
            "province",
            "active",
            "2026-01-01",
            "2027-01-01",
            [],
        ],
        errors.CheckViolation,
    )
    reject(
        insert_sql,
        [
            str(uuid.uuid4()),
            countries_fx.country_id("AR"),
            "AR-X",
            "province",
            "inactive",
            "2026-01-01",
            None,
            [],
        ],
        errors.CheckViolation,
    )
    reject(
        insert_sql,
        [
            str(uuid.uuid4()),
            countries_fx.country_id("AR"),
            "AR-Z",
            "province",
            "active",
            "2026-01-01",
            None,
            [],
        ],
        errors.ExclusionViolation,
    )
    reject(
        insert_sql,
        [
            str(uuid.uuid4()),
            countries_fx.country_id("AR"),
            "US-X",
            "province",
            "active",
            "2026-01-01",
            None,
            [],
        ],
        errors.CheckViolation,
    )
    reject(
        insert_sql,
        [
            str(uuid.uuid4()),
            countries_fx.country_id("AR"),
            "AR-W",
            "province",
            "inactive",
            "2026-01-01",
            "2027-01-01",
            [str(uuid.uuid4())],
        ],
        errors.CheckViolation,
    )
    with psycopg.connect(database_url) as conn:
        with pytest.raises(errors.RestrictViolation):
            with conn.transaction():
                conn.execute("DELETE FROM reference.subdivision WHERE iso_code = 'AR-Z'")
        with pytest.raises(errors.RestrictViolation):
            with conn.transaction():
                conn.execute(
                    "UPDATE reference.subdivision SET subdivision_id = %s::uuid "
                    "WHERE iso_code = 'AR-Z'",
                    [str(uuid.uuid4())],
                )
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute("ALTER ROLE reference_reader LOGIN PASSWORD 'reader-pw'")
        conn.execute("ALTER ROLE reference_loader LOGIN PASSWORD 'loader-pw'")
    reader_url = make_conninfo(database_url, user="reference_reader", password="reader-pw")
    loader_url = make_conninfo(database_url, user="reference_loader", password="loader-pw")
    with psycopg.connect(reader_url) as conn:
        assert conn.execute("SELECT count(*) FROM reference.subdivision").fetchone() == (1,)
        with pytest.raises(errors.InsufficientPrivilege):
            conn.execute("UPDATE reference.subdivision SET status = 'inactive'")
    with psycopg.connect(loader_url) as conn:
        with pytest.raises(errors.InsufficientPrivilege):
            with conn.transaction():
                conn.execute("DELETE FROM reference.subdivision WHERE iso_code = 'AR-Z'")
