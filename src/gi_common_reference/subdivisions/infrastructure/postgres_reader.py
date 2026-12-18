"""Adaptador de lectura de Administrative Subdivisions sobre Postgres (solo lectura)."""

import queue
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Any

import psycopg

from gi_common_reference.subdivisions.domain.errors import describe_error
from gi_common_reference.subdivisions.domain.model import (
    LocaleCatalog,
    LocaleInfo,
    SubdivisionRecord,
)
from gi_common_reference.subdivisions.domain.ports import (
    CoverageView,
    ReaderUnavailable,
    SubdivisionView,
)
from gi_common_reference.subdivisions.infrastructure.conninfo import validate_conninfo

FIELDS = (
    "s.subdivision_id::text AS subdivision_id, s.country_id::text AS country_id, "
    "c.alpha2 AS country_alpha2, s.iso_code, s.category, s.status, "
    "s.valid_from::text AS valid_from, s.valid_to::text AS valid_to, "
    "s.successor_subdivision_ids::text[] AS successors, "
    "n.name, n.locale_id::text AS name_locale_id, n.code AS name_locale_code, "
    "n.name_normalized"
)
FROM_CLAUSE = (
    " FROM reference.subdivision s "
    "JOIN reference.country c ON c.country_id = s.country_id "
    "LEFT JOIN LATERAL ("
    "SELECT nl.locale_id, nl.name, nl.name_normalized, l.code "
    "FROM reference.subdivision_locale nl "
    "LEFT JOIN reference.locale l ON l.locale_id = nl.locale_id "
    "WHERE nl.subdivision_id = s.subdivision_id "
    "AND nl.locale_id = ANY(%(locales)s::uuid[]) "
    "ORDER BY array_position(%(locales)s::uuid[], nl.locale_id) LIMIT 1"
    ") n ON true"
)
FILTERS = (
    " WHERE (%(status)s::text IS NULL OR s.status = %(status)s::text) "
    "AND (%(country)s::uuid IS NULL OR s.country_id = %(country)s::uuid) "
    "AND (%(category)s::text IS NULL OR s.category = %(category)s::text)"
)
SEARCH_FILTER = (
    " AND (lower(s.iso_code) LIKE '%%' || %(like)s || '%%' ESCAPE '!' "
    "OR EXISTS (SELECT 1 FROM reference.subdivision_locale x "
    "WHERE x.subdivision_id = s.subdivision_id "
    "AND x.name_normalized LIKE '%%' || %(like)s || '%%' ESCAPE '!') "
    "OR EXISTS (SELECT 1 FROM reference.subdivision_alias a "
    "WHERE a.subdivision_id = s.subdivision_id "
    "AND a.normalized_alias LIKE '%%' || %(like)s || '%%' ESCAPE '!'))"
)
RANK = (
    "CASE "
    "WHEN lower(s.iso_code) = %(search)s THEN 0 "
    "WHEN EXISTS (SELECT 1 FROM reference.subdivision_locale x "
    "WHERE x.subdivision_id = s.subdivision_id AND x.name_normalized = %(search)s) THEN 1 "
    "WHEN EXISTS (SELECT 1 FROM reference.subdivision_alias a "
    "WHERE a.subdivision_id = s.subdivision_id AND a.normalized_alias = %(search)s) THEN 2 "
    "WHEN lower(s.iso_code) LIKE %(like)s || '%%' ESCAPE '!' "
    "OR EXISTS (SELECT 1 FROM reference.subdivision_locale x "
    "WHERE x.subdivision_id = s.subdivision_id "
    "AND x.name_normalized LIKE %(like)s || '%%' ESCAPE '!') "
    "OR EXISTS (SELECT 1 FROM reference.subdivision_alias a "
    "WHERE a.subdivision_id = s.subdivision_id "
    "AND a.normalized_alias LIKE %(like)s || '%%' ESCAPE '!') THEN 3 "
    "ELSE 4 END"
)


def _like_escape(value: str) -> str:
    """Escapa los comodines de LIKE para buscar el texto literal (`ESCAPE '!'`)."""
    return value.replace("!", "!!").replace("%", "!%").replace("_", "!_")


def _base_sql(with_total: bool = False) -> str:
    fields = FIELDS + (", COUNT(*) OVER() AS total" if with_total else "")
    return f"SELECT {fields}{FROM_CLAUSE}"


class PostgresSubdivisionReader:
    """Sesiones de solo lectura consistentes; reutiliza conexiones sanas por instancia.

    Cada sesión usa una conexión con transacción `REPEATABLE READ READ ONLY`, de modo que la
    versión y los datos salen del mismo estado. La conexión se devuelve al pool al terminar
    (mejora la latencia bajo concurrencia sin compartir una transacción entre sesiones).
    """

    def __init__(self, conninfo: str) -> None:
        self._conninfo = validate_conninfo(conninfo)
        self._idle: queue.LifoQueue[psycopg.Connection[Any]] = queue.LifoQueue(maxsize=32)

    def _acquire(self) -> "psycopg.Connection[Any]":
        try:
            return self._idle.get_nowait()
        except queue.Empty:
            try:
                return psycopg.connect(self._conninfo)
            except psycopg.Error as error:
                raise ReaderUnavailable(describe_error(error)) from None

    def _release(self, connection: "psycopg.Connection[Any]") -> None:
        try:
            self._idle.put_nowait(connection)
        except queue.Full:
            connection.close()

    @contextmanager
    def session(self) -> Iterator["PostgresSubdivisionSession"]:
        connection = self._acquire()
        try:
            connection.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
            connection.read_only = True
            yield PostgresSubdivisionSession(connection)
        except psycopg.OperationalError as error:
            connection.close()
            raise ReaderUnavailable(describe_error(error)) from None
        except BaseException:
            try:
                connection.rollback()
            except psycopg.Error:
                connection.close()
            else:
                self._release(connection)
            raise
        else:
            try:
                connection.commit()
            except psycopg.Error as error:
                connection.close()
                raise ReaderUnavailable(describe_error(error)) from None
            self._release(connection)


class PostgresSubdivisionSession:
    def __init__(self, connection: "psycopg.Connection[Any]") -> None:
        self._connection = connection

    def snapshot_version(self) -> int | None:
        row = self._connection.execute(
            "SELECT max(snapshot_version) FROM reference.subdivision_snapshot"
        ).fetchone()
        return None if row is None else row[0]

    def locale_catalog(self) -> LocaleCatalog:
        version_row = self._connection.execute(
            "SELECT max(snapshot_version) FROM reference.locale_snapshot"
        ).fetchone()
        rows = self._connection.execute(
            "SELECT locale_id::text, code, status FROM reference.locale ORDER BY code"
        ).fetchall()
        return LocaleCatalog(
            None if version_row is None else version_row[0],
            tuple(LocaleInfo(row[0], row[1], row[2]) for row in rows),
        )

    def country_exists(self, country_id: str) -> bool:
        row = self._connection.execute(
            "SELECT 1 FROM reference.country WHERE country_id = %s::uuid", [country_id]
        ).fetchone()
        return row is not None

    def search_subdivisions(
        self,
        *,
        country_id: str | None,
        status: str | None,
        category: str | None,
        locale_ids: tuple[str, ...],
        search: str | None,
        limit: int,
        offset: int,
    ) -> tuple[Sequence[SubdivisionView], int]:
        params: dict[str, Any] = {
            "country": country_id,
            "status": status,
            "category": category,
            "locales": list(locale_ids),
            "search": search,
            "like": None if search is None else _like_escape(search),
            "limit": limit,
            "offset": offset,
        }
        sql = _base_sql(with_total=True) + FILTERS
        if search is not None:
            sql += SEARCH_FILTER
            sql += (
                f" ORDER BY {RANK}, coalesce(n.name_normalized, '') COLLATE \"C\", "
                's.iso_code COLLATE "C", s.subdivision_id'
            )
        else:
            sql += ' ORDER BY s.iso_code COLLATE "C", s.subdivision_id'
        sql += " LIMIT %(limit)s OFFSET %(offset)s"
        rows = self._connection.execute(sql, params).fetchall()
        preferred = locale_ids[0] if locale_ids else None
        total = int(rows[0][13]) if rows else self._count_subdivisions(params, search is not None)
        return ([_view(row, preferred) for row in rows], total)

    def _count_subdivisions(self, params: dict[str, Any], with_search: bool) -> int:
        sql = "SELECT count(*) FROM reference.subdivision s" + FILTERS
        if with_search:
            sql += SEARCH_FILTER
        row = self._connection.execute(sql, params).fetchone()
        return 0 if row is None else int(row[0])

    def subdivision_by_id(
        self, subdivision_id: str, locale_ids: tuple[str, ...]
    ) -> SubdivisionView | None:
        params = {"locales": list(locale_ids), "id": subdivision_id}
        row = self._connection.execute(
            _base_sql() + " WHERE s.subdivision_id = %(id)s::uuid", params
        ).fetchone()
        return None if row is None else _view(row, locale_ids[0] if locale_ids else None)

    def subdivision_by_code(
        self, iso_code: str, locale_ids: tuple[str, ...]
    ) -> SubdivisionView | None:
        params = {"locales": list(locale_ids), "code": iso_code}
        row = self._connection.execute(
            _base_sql()
            + " WHERE s.iso_code = %(code)s "
            + "ORDER BY (s.status = 'active') DESC, s.codes_snapshot_version DESC, "
            + "s.subdivision_id LIMIT 1",
            params,
        ).fetchone()
        return None if row is None else _view(row, locale_ids[0] if locale_ids else None)

    def coverage(self, country_id: str) -> CoverageView | None:
        row = self._connection.execute(
            "SELECT cov.country_id::text, cov.status, cov.justification "
            "FROM reference.subdivision_coverage cov "
            "WHERE cov.snapshot_version = (SELECT max(snapshot_version) "
            "FROM reference.subdivision_snapshot) AND cov.country_id = %s::uuid",
            [country_id],
        ).fetchone()
        return None if row is None else CoverageView(row[0], row[1], row[2])


def _view(row: tuple[Any, ...], preferred_locale_id: str | None) -> SubdivisionView:
    record = SubdivisionRecord(
        subdivision_id=row[0],
        country_id=row[1],
        iso_code=row[3],
        category=row[4],
        status=row[5],
        valid_from=row[6],
        valid_to=row[7],
        successor_subdivision_ids=tuple(sorted(row[8] or ())),
    )
    name_locale_id = row[10]
    return SubdivisionView(
        record=record,
        country_alpha2=row[2],
        name=row[9],
        name_locale_id=name_locale_id,
        name_locale_code=row[11],
        name_is_fallback=(
            preferred_locale_id is not None
            and name_locale_id is not None
            and name_locale_id != preferred_locale_id
        ),
    )
