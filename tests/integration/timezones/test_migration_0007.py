"""Migración 0007 (Time Zones): constraints, triggers, privilegios y downgrade."""

import uuid
from typing import Any

import psycopg
import pytest
from alembic import command
from alembic.script import ScriptDirectory
from psycopg import errors, sql

from tests.conftest import alembic_config
from tests.integration.test_migration_0001 import columns_of, insert, locale_row, rejected
from tests.integration.test_migration_0001 import snapshot_row as locale_snapshot_row
from tests.integration.test_migration_0002 import as_role

COLUMNS = {
    "timezone_snapshot": [
        "snapshot_version",
        "content_digest",
        "locale_snapshot_version",
        "country_snapshot_version",
        "tzdb_version",
        "tzdb_profile",
        "tzdb_files",
        "provenance",
        "artifact",
        "incorporated_at",
    ],
    "timezone": [
        "timezone_id",
        "iana_name",
        "kind",
        "status",
        "first_snapshot_version",
        "last_changed_snapshot_version",
    ],
    "timezone_alias": ["alias", "timezone_id", "first_snapshot_version"],
    "country_timezone": ["country_id", "timezone_id", "source"],
    "timezone_locale": ["timezone_id", "locale_id", "label", "search_terms", "source"],
}
LOCALE = str(uuid.uuid4())
COUNTRY = str(uuid.uuid4())
ZONE = str(uuid.uuid4())
ALIAS_TARGET = str(uuid.uuid4())


def region_snapshot_row() -> dict[str, Any]:
    return {
        "snapshot_version": 1,
        "content_digest": "sha256:" + "c" * 64,
        "locale_snapshot_version": 1,
        "required_locales_version": 1,
        "provenance": "{}",
        "artifact": "{}",
    }


def country_snapshot_row() -> dict[str, Any]:
    return {
        "snapshot_version": 1,
        "content_digest": "sha256:" + "d" * 64,
        "locale_snapshot_version": 1,
        "region_snapshot_version": 1,
        "region_current_snapshot_version": 1,
        "required_locales_version": 1,
        "provenance": "{}",
        "artifact": "{}",
    }


def country_row() -> dict[str, Any]:
    return {
        "country_id": COUNTRY,
        "alpha2": "AR",
        "alpha3": "ARG",
        "numeric_code": "032",
        "region_id": None,
        "subregion_id": None,
        "calling_code": None,
        "status": "active",
        "replacement_country_ids": [],
        "first_snapshot_version": 1,
        "codes_snapshot_version": 1,
        "last_changed_snapshot_version": 1,
    }


def timezone_snapshot_row(**overrides: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "snapshot_version": 1,
        "content_digest": "sha256:" + "a" * 64,
        "locale_snapshot_version": 1,
        "country_snapshot_version": 1,
        "tzdb_version": "2025b",
        "tzdb_profile": "tzdb-iana-v1",
        "tzdb_files": "[]",
        "provenance": "{}",
        "artifact": "{}",
    }
    return {**row, **overrides}


def zone_row(zone_id: str = ZONE, **overrides: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "timezone_id": zone_id,
        "iana_name": "America/Argentina/Buenos_Aires",
        "kind": "geographic",
        "status": "active",
        "first_snapshot_version": 1,
        "last_changed_snapshot_version": 1,
    }
    return {**row, **overrides}


@pytest.fixture
def base(conn: psycopg.Connection) -> psycopg.Connection:
    insert(conn, "locale_snapshot", locale_snapshot_row())
    insert(conn, "locale", locale_row(locale_id=LOCALE, code="es"))
    insert(conn, "region_snapshot", region_snapshot_row())
    insert(conn, "country_snapshot", country_snapshot_row())
    insert(conn, "country", country_row())
    insert(conn, "timezone_snapshot", timezone_snapshot_row())
    insert(conn, "timezone", zone_row())
    return conn


def test_columns_and_no_tenant_or_offset_columns(conn: psycopg.Connection) -> None:
    for table, columns in COLUMNS.items():
        assert columns_of(conn, table) == columns
        assert not {"tenant_id", "offset", "dst", "utc_offset"} & set(columns)


def test_valid_rows_and_cross_module_fks(base: psycopg.Connection) -> None:
    insert(
        base,
        "timezone_alias",
        {"alias": "America/Buenos_Aires", "timezone_id": ZONE, "first_snapshot_version": 1},
    )
    insert(
        base,
        "country_timezone",
        {"country_id": COUNTRY, "timezone_id": ZONE, "source": "zone1970.tab"},
    )
    insert(
        base,
        "timezone_locale",
        {
            "timezone_id": ZONE,
            "locale_id": LOCALE,
            "label": "Hora argentina",
            "search_terms": ["Argentina"],
            "source": "sintético",
        },
    )
    with rejected(errors.ForeignKeyViolation, "country_timezone_country_fk"):
        insert(
            base,
            "country_timezone",
            {"country_id": str(uuid.uuid4()), "timezone_id": ZONE, "source": "zone1970.tab"},
        )
    with rejected(errors.ForeignKeyViolation, "timezone_locale_locale_fk"):
        insert(
            base,
            "timezone_locale",
            {
                "timezone_id": ZONE,
                "locale_id": str(uuid.uuid4()),
                "label": "x",
                "search_terms": [],
                "source": "x",
            },
        )
    with rejected(errors.ForeignKeyViolation, "timezone_snapshot_country_snapshot_fk"):
        insert(
            base,
            "timezone_snapshot",
            timezone_snapshot_row(snapshot_version=2, country_snapshot_version=99),
        )


def test_uniqueness_format_and_disjoint_names(base: psycopg.Connection) -> None:
    with rejected(errors.CheckViolation, "timezone_iana_name_format"):
        insert(base, "timezone", zone_row(ALIAS_TARGET, iana_name="bad name"))
    with rejected(errors.CheckViolation, "timezone_kind_valid"):
        insert(base, "timezone", zone_row(ALIAS_TARGET, iana_name="Europe/Madrid", kind="other"))
    insert(base, "timezone", zone_row(ALIAS_TARGET, iana_name="Europe/Madrid"))
    with rejected(errors.UniqueViolation):
        insert(base, "timezone", zone_row(str(uuid.uuid4()), iana_name="europe/madrid"))
    with rejected(errors.UniqueViolation, "timezone_canonical_alias_disjoint"):
        insert(
            base,
            "timezone_alias",
            {"alias": "europe/madrid", "timezone_id": ZONE, "first_snapshot_version": 1},
        )
    with rejected(errors.CheckViolation, "country_timezone_source_trimmed"):
        insert(
            base, "country_timezone", {"country_id": COUNTRY, "timezone_id": ZONE, "source": "  "}
        )
    insert(
        base,
        "country_timezone",
        {"country_id": COUNTRY, "timezone_id": ZONE, "source": "zone1970.tab"},
    )
    with rejected(errors.UniqueViolation, "country_timezone_pkey"):
        insert(
            base,
            "country_timezone",
            {"country_id": COUNTRY, "timezone_id": ZONE, "source": "zone.tab"},
        )


def test_immutability_and_delete_protection(base: psycopg.Connection) -> None:
    insert(
        base,
        "timezone_alias",
        {"alias": "US/Eastern", "timezone_id": ZONE, "first_snapshot_version": 1},
    )
    with rejected(errors.RestrictViolation):
        base.execute("UPDATE reference.timezone SET kind = 'fixed_offset'")
    with rejected(errors.RestrictViolation):
        base.execute("DELETE FROM reference.timezone")
    with rejected(errors.RestrictViolation):
        base.execute("UPDATE reference.timezone_alias SET timezone_id = %s::uuid", [ALIAS_TARGET])
    with rejected(errors.RestrictViolation):
        base.execute("DELETE FROM reference.timezone_alias")
    with rejected(errors.RestrictViolation):
        base.execute("DELETE FROM reference.timezone_snapshot")
    base.execute("UPDATE reference.timezone SET status = 'inactive'")
    with rejected(errors.CheckViolation, "timezone_rename_requires_alias"):
        base.execute("UPDATE reference.timezone SET iana_name = 'America/Argentina/Cordoba'")
    # El alias de respaldo conserva la escritura exacta del nombre anterior (igual que el dominio).
    with rejected(errors.CheckViolation, "timezone_rename_requires_alias"):
        with base.transaction():
            base.execute("UPDATE reference.timezone SET iana_name = 'America/Argentina/Cordoba'")
            insert(
                base,
                "timezone_alias",
                {
                    "alias": "america/argentina/buenos_aires",
                    "timezone_id": ZONE,
                    "first_snapshot_version": 1,
                },
            )
    with base.transaction():
        base.execute("UPDATE reference.timezone SET iana_name = 'America/Argentina/Cordoba'")
        insert(
            base,
            "timezone_alias",
            {
                "alias": "America/Argentina/Buenos_Aires",
                "timezone_id": ZONE,
                "first_snapshot_version": 1,
            },
        )
    assert base.execute("SELECT iana_name, status FROM reference.timezone").fetchone() == (
        "America/Argentina/Cordoba",
        "inactive",
    )


def test_privileges_reader_and_loader(base: psycopg.Connection) -> None:
    for role in ("anon", "authenticated", "public"):
        for table in COLUMNS:
            for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE"):
                granted = base.execute(
                    "SELECT has_table_privilege(%s, %s, %s)",
                    [role, f"reference.{table}", privilege],
                ).fetchone()
                assert granted == (False,)
    for _ in as_role(base, "reference_reader"):
        for table in COLUMNS:
            base.execute(sql.SQL("SELECT * FROM reference.{}").format(sql.Identifier(table)))
        with rejected(errors.InsufficientPrivilege):
            base.execute("INSERT INTO reference.timezone_alias VALUES ('X', %s::uuid, 1)", [ZONE])
    for _ in as_role(base, "reference_loader"):
        base.execute("UPDATE reference.timezone SET status = 'inactive'")
        insert(
            base,
            "timezone_alias",
            {"alias": "UTC", "timezone_id": ZONE, "first_snapshot_version": 1},
        )
        with rejected(errors.InsufficientPrivilege):
            base.execute("DELETE FROM reference.timezone_alias")
        with rejected(errors.InsufficientPrivilege):
            base.execute("DELETE FROM reference.timezone")


def objects_outside_time_zones(conn: psycopg.Connection) -> dict[str, Any]:
    """Todo lo que no es de Time Zones: columnas, funciones, constraints, triggers, índices y
    privilegios (incluye los objetos de Administrative Subdivisions)."""
    queries = {
        "columns": "SELECT table_name, column_name, data_type FROM information_schema.columns "
        "WHERE table_schema = 'reference' AND table_name !~ 'timezone' ORDER BY 1, 2",
        "functions": "SELECT proname FROM pg_proc "
        "WHERE pronamespace = 'reference'::regnamespace AND proname !~ '^tz_' ORDER BY 1",
        "constraints": "SELECT conrelid::regclass::text, conname FROM pg_constraint "
        "WHERE connamespace = 'reference'::regnamespace "
        "AND conrelid::regclass::text !~ 'timezone' ORDER BY 1, 2",
        "triggers": "SELECT c.relname, t.tgname FROM pg_trigger t "
        "JOIN pg_class c ON c.oid = t.tgrelid WHERE NOT t.tgisinternal "
        "AND c.relnamespace = 'reference'::regnamespace AND c.relname !~ 'timezone' ORDER BY 1, 2",
        "indexes": "SELECT tablename, indexdef FROM pg_indexes "
        "WHERE schemaname = 'reference' AND tablename !~ 'timezone' ORDER BY 1, 2",
        "table_grants": "SELECT grantee, table_name, privilege_type "
        "FROM information_schema.role_table_grants "
        "WHERE table_schema = 'reference' AND table_name !~ 'timezone' ORDER BY 1, 2, 3",
        "column_grants": "SELECT grantee, table_name, column_name, privilege_type "
        "FROM information_schema.column_privileges "
        "WHERE table_schema = 'reference' AND table_name !~ 'timezone' ORDER BY 1, 2, 3, 4",
    }
    return {name: conn.execute(query).fetchall() for name, query in queries.items()}


def test_downgrade_to_0006_removes_only_the_time_zones_objects(database_url: str) -> None:
    config = alembic_config(database_url)
    with psycopg.connect(database_url, autocommit=True) as conn:
        before = objects_outside_time_zones(conn)
    command.downgrade(config, "0006")
    with psycopg.connect(database_url, autocommit=True) as conn:
        for table in COLUMNS:
            assert conn.execute("SELECT to_regclass(%s)", [f"reference.{table}"]).fetchone() == (
                None,
            )
        assert conn.execute(
            "SELECT count(*) FROM pg_proc WHERE pronamespace = 'reference'::regnamespace "
            "AND proname ~ '^tz_'"
        ).fetchone() == (0,)
        assert conn.execute("SELECT to_regclass('reference.subdivision')").fetchone() == (
            "reference.subdivision",
        )
        assert objects_outside_time_zones(conn) == before  # 0001-0006 intactos
        assert conn.execute("SELECT version_num FROM reference.alembic_version").fetchone() == (
            "0006",
        )
    command.upgrade(config, "head")
    with psycopg.connect(database_url, autocommit=True) as conn:
        assert objects_outside_time_zones(conn) == before
        assert conn.execute("SELECT version_num FROM reference.alembic_version").fetchone() == (
            "0007",
        )


def test_migration_0007_follows_0006() -> None:
    script = ScriptDirectory.from_config(alembic_config("postgresql://x/y"))
    revision = script.get_revision("0007")
    assert revision is not None and revision.down_revision == "0006"
    assert script.get_heads() == ["0007"]
