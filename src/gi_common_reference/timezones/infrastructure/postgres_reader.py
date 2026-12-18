"""Adaptador de lectura de Time Zones sobre Postgres: la API se conecta con `reference_reader`."""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Any

import psycopg

from gi_common_reference.timezones.domain.errors import describe_error
from gi_common_reference.timezones.domain.model import Publication, TimeZoneRecord
from gi_common_reference.timezones.domain.ports import (
    ReaderUnavailable,
    TimeZoneView,
)
from gi_common_reference.timezones.infrastructure.conninfo import validate_conninfo
from gi_common_reference.timezones.infrastructure.postgres_repository import publication_from_row

TIMEZONE_COLUMNS = "timezone_id::text, iana_name, kind, status"


class PostgresTimeZoneReader:
    def __init__(self, conninfo: str) -> None:
        self._conninfo = validate_conninfo(conninfo)

    @contextmanager
    def session(self) -> Iterator["PostgresTimeZoneSession"]:
        try:
            connection = psycopg.connect(self._conninfo)
        except psycopg.Error as error:
            raise ReaderUnavailable(describe_error(error)) from None
        try:
            with connection:
                connection.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
                connection.read_only = True
                yield PostgresTimeZoneSession(connection)
        except psycopg.OperationalError as error:
            raise ReaderUnavailable(describe_error(error)) from None


class PostgresTimeZoneSession:
    def __init__(self, connection: "psycopg.Connection[Any]") -> None:
        self._connection = connection

    def snapshot_version(self) -> int | None:
        row = self._connection.execute(
            "SELECT max(snapshot_version) FROM reference.timezone_snapshot"
        ).fetchone()
        return None if row is None or row[0] is None else int(row[0])

    def publication(self) -> Publication | None:
        row = self._connection.execute(
            "SELECT snapshot_version, content_digest, locale_snapshot_version, "
            "country_snapshot_version, tzdb_version, tzdb_profile, tzdb_files, provenance "
            "FROM reference.timezone_snapshot ORDER BY snapshot_version DESC LIMIT 1"
        ).fetchone()
        return None if row is None else publication_from_row(row)

    def locale_exists(self, locale_id: str) -> bool:
        row = self._connection.execute(
            "SELECT 1 FROM reference.locale WHERE locale_id = %s::uuid", [locale_id]
        ).fetchone()
        return row is not None

    def country_exists(self, country_id: str) -> bool:
        row = self._connection.execute(
            "SELECT 1 FROM reference.country WHERE country_id = %s::uuid", [country_id]
        ).fetchone()
        return row is not None

    def timezone_by_id(self, timezone_id: str, locale_id: str | None) -> TimeZoneView | None:
        rows = self._connection.execute(
            f"SELECT {TIMEZONE_COLUMNS} FROM reference.timezone WHERE timezone_id = %s::uuid",
            [timezone_id],
        ).fetchall()
        views = self._views(rows, locale_id)
        return views[0] if views else None

    def timezone_by_identifier(
        self, identifier: str, locale_id: str | None
    ) -> tuple[str, TimeZoneView] | None:
        rows = self._connection.execute(
            f"SELECT {TIMEZONE_COLUMNS} FROM reference.timezone WHERE lower(iana_name) = lower(%s)",
            [identifier],
        ).fetchall()
        match = "canonical"
        if not rows:
            rows = self._connection.execute(
                "SELECT t.timezone_id::text, t.iana_name, t.kind, t.status "
                "FROM reference.timezone_alias a JOIN reference.timezone t "
                "ON t.timezone_id = a.timezone_id WHERE lower(a.alias) = lower(%s)",
                [identifier],
            ).fetchall()
            match = "alias"
        views = self._views(rows, locale_id)
        return (match, views[0]) if views else None

    def timezones(
        self,
        *,
        query: str | None,
        country_id: str | None,
        locale_id: str | None,
        include_inactive: bool,
    ) -> Sequence[TimeZoneView]:
        rows = self._connection.execute(
            "SELECT t.timezone_id::text, t.iana_name, t.kind, t.status "
            "FROM reference.timezone t WHERE (%(inactive)s OR t.status = 'active') "
            "AND (%(country)s::uuid IS NULL OR EXISTS ("
            "SELECT 1 FROM reference.country_timezone ct WHERE ct.timezone_id = t.timezone_id "
            "AND ct.country_id = %(country)s::uuid))",
            {"inactive": include_inactive, "country": country_id},
        ).fetchall()
        return self._views(rows, locale_id)

    def _views(self, rows: Sequence[tuple[Any, ...]], locale_id: str | None) -> list[TimeZoneView]:
        if not rows:
            return []
        records = [
            TimeZoneRecord(str(row[0]), str(row[1]), str(row[2]), str(row[3])) for row in rows
        ]
        ids = [r.timezone_id for r in records]
        aliases: dict[str, list[str]] = {}
        for timezone_id, alias in self._connection.execute(
            "SELECT timezone_id::text, alias FROM reference.timezone_alias "
            "WHERE timezone_id = ANY(%s::uuid[]) ORDER BY alias",
            [ids],
        ).fetchall():
            aliases.setdefault(str(timezone_id), []).append(str(alias))
        countries: dict[str, list[str]] = {}
        for timezone_id, country_id in self._connection.execute(
            "SELECT timezone_id::text, country_id::text FROM reference.country_timezone "
            "WHERE timezone_id = ANY(%s::uuid[]) ORDER BY country_id",
            [ids],
        ).fetchall():
            countries.setdefault(str(timezone_id), []).append(str(country_id))
        labels: dict[str, tuple[str, str, tuple[str, ...]]] = {}
        if locale_id is not None:
            for timezone_id, label, terms, source in self._connection.execute(
                "SELECT timezone_id::text, label, search_terms, source "
                "FROM reference.timezone_locale "
                "WHERE timezone_id = ANY(%s::uuid[]) AND locale_id = %s::uuid",
                [ids, locale_id],
            ).fetchall():
                labels[str(timezone_id)] = (str(label), str(source), tuple(terms or ()))
        views: list[TimeZoneView] = []
        for record in records:
            localization = labels.get(record.timezone_id)
            if localization is not None:
                label, source, terms = localization
                views.append(
                    TimeZoneView(
                        record,
                        tuple(aliases.get(record.timezone_id, ())),
                        tuple(countries.get(record.timezone_id, ())),
                        label,
                        source,
                        False,
                        terms,
                    )
                )
            else:
                views.append(
                    TimeZoneView(
                        record,
                        tuple(aliases.get(record.timezone_id, ())),
                        tuple(countries.get(record.timezone_id, ())),
                        record.iana_name,
                        None,
                        locale_id is not None,
                        (),
                    )
                )
        return views
