"""010: Time Zones depende de Locale y Countries; ningún catálogo anterior depende de Time Zones."""

import re
from pathlib import Path

import psycopg

from tests.integration.currencies.test_dependency_direction import (
    COUNTRIES,
    CURRENCIES,
    LOCALES,
    REGIONS,
    edges,
    targets,
)
from tests.integration.units.test_dependency_direction import SUBDIVISIONS

ROOT = Path(__file__).resolve().parents[3]
UNITS = {
    "unit_snapshot",
    "quantity_kind",
    "unit",
    "quantity_kind_unit",
    "quantity_kind_locale",
    "unit_locale",
}
TIMEZONES = {
    "timezone_snapshot",
    "timezone",
    "timezone_alias",
    "country_timezone",
    "timezone_locale",
}


def test_timezones_depends_only_on_locales_and_countries(conn: psycopg.Connection) -> None:
    assert targets(conn, TIMEZONES) <= TIMEZONES | LOCALES | COUNTRIES
    assert {"locale", "locale_snapshot"} <= targets(conn, TIMEZONES)
    assert {"country", "country_snapshot"} <= targets(conn, TIMEZONES)
    assert ("country_timezone", "country") in edges(conn)
    assert ("timezone_locale", "locale") in edges(conn)


def test_no_earlier_catalog_references_timezones(conn: psycopg.Connection) -> None:
    older = LOCALES | REGIONS | COUNTRIES | CURRENCIES | UNITS | SUBDIVISIONS
    assert not {s for s, t in edges(conn) if t in TIMEZONES and s in older}
    triggers = conn.execute(
        "SELECT c.relname, pg_get_functiondef(t.tgfoid) FROM pg_trigger t "
        "JOIN pg_class c ON c.oid = t.tgrelid "
        "WHERE NOT t.tgisinternal AND c.relnamespace = 'reference'::regnamespace"
    ).fetchall()
    leaking = [t for t, body in triggers if t in older and "timezone" in body.lower()]
    assert leaking == []


def test_no_inverse_dependency_exists_in_the_sources() -> None:
    package = ROOT / "src" / "gi_common_reference"
    for module in ("locales", "regions", "countries", "currencies", "units", "subdivisions"):
        for path in (package / module).rglob("*.py"):
            text = path.read_text("utf-8")
            assert "gi_common_reference.timezones" not in text, path
            assert not re.search(r"^\s*(from|import)\s+.*\btimezones\b", text, re.MULTILINE), path
