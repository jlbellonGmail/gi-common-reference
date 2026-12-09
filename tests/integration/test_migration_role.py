"""//NUEVO: una migración real debe crear objetos con el dueño elegido."""

import uuid

import psycopg
import pytest
from alembic import command
from psycopg import sql

from tests.conftest import alembic_config, with_database


def test_migration_role_owns_all_reference_objects(
    postgres_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    name = f"owner_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(postgres_url, autocommit=True) as admin:
        admin.execute("CREATE ROLE reference_owner NOLOGIN")
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    url = with_database(postgres_url, name)
    try:
        with psycopg.connect(url, autocommit=True) as admin:
            admin.execute("CREATE SCHEMA reference AUTHORIZATION reference_owner")
            # La extensión es infraestructura; la instala el administrador, no el dueño.
            admin.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
        monkeypatch.setenv("REFERENCE_MIGRATION_ROLE", "reference_owner")
        command.upgrade(alembic_config(url), "head")
        with psycopg.connect(url) as admin:
            owners = admin.execute(
                "SELECT pg_get_userbyid(c.relowner) FROM pg_class c "
                "JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = 'reference' AND c.relkind IN ('r', 'v', 'S') "
                "UNION "
                "SELECT pg_get_userbyid(p.proowner) FROM pg_proc p "
                "JOIN pg_namespace n ON n.oid = p.pronamespace "
                "WHERE n.nspname = 'reference'"
            ).fetchall()
            assert owners == [("reference_owner",)]
            assert admin.execute(
                "SELECT version_num FROM reference.alembic_version"
            ).fetchone() == ("0005",)
    finally:
        with psycopg.connect(postgres_url, autocommit=True) as admin:
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))
            admin.execute("DROP ROLE reference_owner")
