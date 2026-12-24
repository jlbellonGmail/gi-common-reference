"""Adaptador de Postgres para incorporación e inspección del catálogo Time Zones."""

from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from typing import Any

import psycopg
from psycopg import errors
from psycopg.types.json import Jsonb

from gi_common_reference.timezones.domain.errors import (
    ConstraintRejected,
    PersistenceError,
    describe_error,
)
from gi_common_reference.timezones.domain.model import (
    AliasRecord,
    CatalogState,
    CountryCatalog,
    CountryInfo,
    CountryTimeZoneRecord,
    LocaleCatalog,
    LocaleInfo,
    LocalizationRecord,
    Provenance,
    ProvenanceSource,
    TimeZoneRecord,
    TzdbFile,
    TzdbInfo,
)
from gi_common_reference.timezones.domain.snapshot import HistoricalSnapshot
from gi_common_reference.timezones.infrastructure.conninfo import validate_conninfo

LOCK_NAME = "gi-common-reference.timezones.incorporation"
LOCALES_LOCK_NAME = "gi-common-reference.locales.incorporation"
COUNTRIES_LOCK_NAME = "gi-common-reference.countries.incorporation"


class PostgresTimeZoneRepository:
    def __init__(self, conninfo: str) -> None:
        self._conninfo = validate_conninfo(conninfo)

    @contextmanager
    def transaction(self) -> Iterator["PostgresTimeZoneTransaction"]:
        try:
            with psycopg.connect(self._conninfo) as connection:
                connection.execute(
                    "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", [LOCK_NAME]
                )
                for shared in (LOCALES_LOCK_NAME, COUNTRIES_LOCK_NAME):
                    connection.execute(
                        "SELECT pg_advisory_xact_lock_shared(hashtextextended(%s, 0))",
                        [shared],
                    )
                yield PostgresTimeZoneTransaction(connection)
        except errors.IntegrityError as error:
            raise ConstraintRejected(error.diag.constraint_name, error.sqlstate) from None
        except psycopg.Error as error:
            raise PersistenceError(describe_error(error)) from None

    @contextmanager
    def inspect(self) -> Iterator["PostgresCatalogView"]:
        try:
            with psycopg.connect(self._conninfo) as connection:
                connection.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
                connection.read_only = True
                yield PostgresCatalogView(connection)
        except psycopg.Error as error:
            raise PersistenceError(describe_error(error)) from None


class PostgresCatalogView:
    def __init__(self, connection: "psycopg.Connection[Any]") -> None:
        self._connection = connection

    def history(self) -> Sequence[HistoricalSnapshot]:
        rows = self._connection.execute(
            "SELECT snapshot_version, content_digest FROM reference.timezone_snapshot "
            "ORDER BY snapshot_version"
        ).fetchall()
        return [HistoricalSnapshot(int(row[0]), str(row[1])) for row in rows]

    def current_state(self) -> CatalogState:
        timezones = tuple(
            TimeZoneRecord(str(row[0]), str(row[1]), str(row[2]), str(row[3]))
            for row in self._connection.execute(
                "SELECT timezone_id::text, iana_name, kind, status "
                "FROM reference.timezone ORDER BY iana_name"
            ).fetchall()
        )
        aliases = tuple(
            AliasRecord(str(row[0]), str(row[1]))
            for row in self._connection.execute(
                "SELECT alias, timezone_id::text FROM reference.timezone_alias ORDER BY alias"
            ).fetchall()
        )
        associations = tuple(
            CountryTimeZoneRecord(str(row[0]), str(row[1]), str(row[2]))
            for row in self._connection.execute(
                "SELECT country_id::text, timezone_id::text, source "
                "FROM reference.country_timezone ORDER BY country_id, timezone_id"
            ).fetchall()
        )
        localizations = tuple(
            LocalizationRecord(
                str(row[0]), str(row[1]), str(row[2]), tuple(row[3] or ()), str(row[4])
            )
            for row in self._connection.execute(
                "SELECT timezone_id::text, locale_id::text, label, search_terms, source "
                "FROM reference.timezone_locale ORDER BY timezone_id, locale_id"
            ).fetchall()
        )
        return CatalogState(timezones, aliases, associations, localizations, self._tzdb())

    def _tzdb(self) -> TzdbInfo | None:
        row = self._connection.execute(
            "SELECT tzdb_version, tzdb_profile, tzdb_files FROM reference.timezone_snapshot "
            "ORDER BY snapshot_version DESC LIMIT 1"
        ).fetchone()
        if row is None:
            return None
        files = tuple(TzdbFile(str(item["name"]), str(item["sha256"])) for item in row[2])
        return TzdbInfo(str(row[0]), str(row[1]), files)

    def locale_catalog(self) -> LocaleCatalog:
        row = self._connection.execute(
            "SELECT max(snapshot_version) FROM reference.locale_snapshot"
        ).fetchone()
        version = None if row is None or row[0] is None else int(row[0])
        locales = tuple(
            LocaleInfo(str(item[0]), str(item[1]), str(item[2]))
            for item in self._connection.execute(
                "SELECT locale_id::text, code, status FROM reference.locale ORDER BY code"
            ).fetchall()
        )
        return LocaleCatalog(version, locales)

    def country_catalog(self) -> CountryCatalog:
        row = self._connection.execute(
            "SELECT max(snapshot_version) FROM reference.country_snapshot"
        ).fetchone()
        version = None if row is None or row[0] is None else int(row[0])
        countries = tuple(
            CountryInfo(str(item[0]), str(item[1]))
            for item in self._connection.execute(
                "SELECT country_id::text, status FROM reference.country"
            ).fetchall()
        )
        return CountryCatalog(version, countries)


class PostgresTimeZoneTransaction(PostgresCatalogView):
    def insert_snapshot(
        self,
        document: Mapping[str, Any],
        locale_snapshot_version: int,
        country_snapshot_version: int,
    ) -> None:
        tzdb = document["tzdb"]
        self._connection.execute(
            "INSERT INTO reference.timezone_snapshot "
            "(snapshot_version, content_digest, locale_snapshot_version, "
            "country_snapshot_version, tzdb_version, tzdb_profile, tzdb_files, "
            "provenance, artifact) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            [
                document["snapshot_version"],
                document["content_digest"],
                locale_snapshot_version,
                country_snapshot_version,
                tzdb["version"],
                tzdb["profile"],
                Jsonb(tzdb["files"]),
                Jsonb(document["provenance"]),
                Jsonb(document),
            ],
        )

    def insert_timezones(self, records: Sequence[TimeZoneRecord], version: int) -> None:
        with self._connection.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO reference.timezone "
                "(timezone_id, iana_name, kind, status, first_snapshot_version, "
                "last_changed_snapshot_version) VALUES (%s::uuid, %s, %s, %s, %s, %s)",
                [[r.timezone_id, r.iana_name, r.kind, r.status, version, version] for r in records],
            )

    def update_timezones(self, records: Sequence[TimeZoneRecord], version: int) -> None:
        with self._connection.cursor() as cursor:
            cursor.executemany(
                "UPDATE reference.timezone SET iana_name = %s, status = %s, "
                "last_changed_snapshot_version = %s WHERE timezone_id = %s::uuid",
                [[r.iana_name, r.status, version, r.timezone_id] for r in records],
            )

    def insert_aliases(self, aliases: Sequence[AliasRecord], version: int) -> None:
        with self._connection.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO reference.timezone_alias (alias, timezone_id, first_snapshot_version) "
                "VALUES (%s, %s::uuid, %s)",
                [[a.alias, a.timezone_id, version] for a in aliases],
            )

    def replace_associations(self, associations: Sequence[CountryTimeZoneRecord]) -> None:
        self._connection.execute("DELETE FROM reference.country_timezone")
        with self._connection.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO reference.country_timezone (country_id, timezone_id, source) "
                "VALUES (%s::uuid, %s::uuid, %s)",
                [[a.country_id, a.timezone_id, a.source] for a in associations],
            )

    def replace_localizations(self, localizations: Sequence[LocalizationRecord]) -> None:
        self._connection.execute("DELETE FROM reference.timezone_locale")
        with self._connection.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO reference.timezone_locale "
                "(timezone_id, locale_id, label, search_terms, source) "
                "VALUES (%s::uuid, %s::uuid, %s, %s, %s)",
                [
                    [loc.timezone_id, loc.locale_id, loc.label, list(loc.search_terms), loc.source]
                    for loc in localizations
                ],
            )

    def check_constraints(self) -> None:
        self._connection.execute("SET CONSTRAINTS ALL IMMEDIATE")


def publication_from_row(row: tuple[Any, ...]) -> Any:
    from gi_common_reference.timezones.domain.model import Publication

    files = tuple(
        TzdbFile(str(item.get("name", "")), str(item.get("sha256", "")))
        for item in (row[6] or [])
        if isinstance(item, Mapping)
    )
    provenance_doc = row[7] or {}
    sources = tuple(
        ProvenanceSource(
            str(item.get("role", "")),
            str(item.get("name", "")),
            str(item.get("edition", "")),
            str(item.get("retrieved_at", "")),
            str(item.get("location", "")),
            str(item.get("checksum", "")),
            str(item.get("license", "")),
        )
        for item in provenance_doc.get("sources", [])
        if isinstance(item, Mapping)
    )
    provenance = Provenance(sources, tuple(provenance_doc.get("unresolved_conflicts", [])))
    return Publication(
        int(row[0]),
        TzdbInfo(str(row[4]), str(row[5]), files),
        provenance,
        int(row[2]),
        int(row[3]),
    )
