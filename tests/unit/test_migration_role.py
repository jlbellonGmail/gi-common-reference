"""//NUEVO: selección del rol efectivo antes de cualquier DDL de Alembic."""

import runpy
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import sqlalchemy
from alembic import context

ROOT = Path(__file__).resolve().parents[2]


def prepare(monkeypatch: pytest.MonkeyPatch) -> tuple[MagicMock, MagicMock, MagicMock]:
    monkeypatch.delenv("REFERENCE_MIGRATION_ROLE", raising=False)
    monkeypatch.setenv("REFERENCE_MIGRATION_DATABASE_URL", "postgresql://unused/unused")
    config = MagicMock()
    config.get_main_option.return_value = None
    monkeypatch.setattr(context, "config", config, raising=False)
    monkeypatch.setattr(context, "is_offline_mode", lambda: False)
    monkeypatch.setattr(context, "configure", MagicMock())
    monkeypatch.setattr(context, "begin_transaction", MagicMock())
    migrate = MagicMock()
    monkeypatch.setattr(context, "run_migrations", migrate)
    connection = MagicMock()
    connection.scalar.return_value = True
    engine = MagicMock()
    connection.engine = engine
    engine.connect.return_value = connection
    factory = MagicMock(return_value=engine)
    monkeypatch.setattr(sqlalchemy, "create_engine", factory)
    return connection, migrate, factory


def execute_env() -> None:
    runpy.run_path(str(ROOT / "migrations" / "env.py"))


def test_owner_role_is_selected_before_schema_ddl(monkeypatch: pytest.MonkeyPatch) -> None:
    connection, migrate, _ = prepare(monkeypatch)
    monkeypatch.setenv("REFERENCE_MIGRATION_ROLE", "reference_owner")
    execute_env()
    assert [str(call.args[0]) for call in connection.execute.call_args_list] == [
        "SET ROLE reference_owner",
    ]
    connection.commit.assert_called_once()
    migrate.assert_called_once()
    connection.engine.dispose.assert_called_once()


def test_unconfigured_role_keeps_existing_behavior(monkeypatch: pytest.MonkeyPatch) -> None:
    connection, migrate, _ = prepare(monkeypatch)
    execute_env()
    assert [str(call.args[0]) for call in connection.execute.call_args_list] == [
        "CREATE SCHEMA IF NOT EXISTS reference",
    ]
    migrate.assert_called_once()


@pytest.mark.parametrize(
    "role", ["", "postgres", "reference_loader", "reference_owner; RESET ROLE"]
)
def test_invalid_role_fails_before_connecting(
    monkeypatch: pytest.MonkeyPatch, role: str
) -> None:
    _, migrate, factory = prepare(monkeypatch)
    monkeypatch.setenv("REFERENCE_MIGRATION_ROLE", role)
    with pytest.raises(RuntimeError, match="solo admite reference_owner"):
        execute_env()
    factory.assert_not_called()
    migrate.assert_not_called()


def test_set_role_failure_stops_migrations(monkeypatch: pytest.MonkeyPatch) -> None:
    connection, migrate, _ = prepare(monkeypatch)
    monkeypatch.setenv("REFERENCE_MIGRATION_ROLE", "reference_owner")
    connection.execute.side_effect = RuntimeError("permission denied to set role")
    with pytest.raises(RuntimeError, match="permission denied"):
        execute_env()
    assert connection.execute.call_count == 1
    connection.commit.assert_not_called()
    migrate.assert_not_called()
    connection.engine.dispose.assert_called_once()


def test_missing_or_wrong_schema_owner_stops_migrations(monkeypatch: pytest.MonkeyPatch) -> None:
    connection, migrate, _ = prepare(monkeypatch)
    monkeypatch.setenv("REFERENCE_MIGRATION_ROLE", "reference_owner")
    connection.scalar.return_value = False
    with pytest.raises(RuntimeError, match="debe existir y pertenecer"):
        execute_env()
    connection.commit.assert_not_called()
    migrate.assert_not_called()
    connection.engine.dispose.assert_called_once()
