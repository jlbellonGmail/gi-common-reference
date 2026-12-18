"""Adaptador de Postgres para la incorporación de Administrative Subdivisions."""

from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from typing import Any

import psycopg
from psycopg import errors
from psycopg.types.json import Jsonb

from gi_common_reference.subdivisions.domain.codes import normalize_search
from gi_common_reference.subdivisions.domain.errors import (
    ConstraintRejected,
    PersistenceError,
    describe_error,
)
from gi_common_reference.subdivisions.domain.model import (
    AliasRecord,
    CatalogState,
    CountryCatalog,
    CountryInfo,
    CoverageRecord,
    LocaleCatalog,
    LocaleInfo,
    NameRecord,
    Recoding,
    SubdivisionRecord,
)
from gi_common_reference.subdivisions.domain.snapshot import HistoricalSnapshot
from gi_common_reference.subdivisions.infrastructure.conninfo import validate_conninfo

LOCK_NAME = "gi-common-reference.subdivisions.incorporation"
LOCALES_LOCK_NAME = "gi-common-reference.locales.incorporation"
COUNTRIES_LOCK_NAME = "gi-common-reference.countries.incorporation"

HISTORICAL_CODES = (
    "SELECT r.previous_iso_code, r.subdivision_id::text "
    "FROM reference.subdivision_recoding r JOIN reference.subdivision s USING (subdivision_id) "
    "WHERE r.previous_iso_code <> s.iso_code ORDER BY 1, 2"
)


class PostgresSubdivisionRepository:
    """Cada `transaction()` abre una conexión, toma los locks y confirma o deshace todo."""

    def __init__(self, conninfo: str) -> None:
        self._conninfo = validate_conninfo(conninfo)

    @contextmanager
    def transaction(self) -> Iterator["PostgresSubdivisionTransaction"]:
        try:
            with psycopg.connect(self._conninfo) as connection:
                connection.execute(
                    "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", [LOCK_NAME]
                )
                for shared in (LOCALES_LOCK_NAME, COUNTRIES_LOCK_NAME):
                    connection.execute(
                        "SELECT pg_advisory_xact_lock_shared(hashtextextended(%s, 0))", [shared]
                    )
                yield PostgresSubdivisionTransaction(connection)
        except errors.IntegrityError as error:
            raise ConstraintRejected(
                error.diag.constraint_name,
                error.sqlstate,
                isinstance(error, errors.ForeignKeyViolation),
            ) from None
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
            "SELECT snapshot_version, content_digest FROM reference.subdivision_snapshot "
            "ORDER BY snapshot_version"
        ).fetchall()
        return [HistoricalSnapshot(version, digest) for version, digest in rows]

    def current_state(self) -> CatalogState:
        execute = self._connection.execute
        subdivisions = execute(
            "SELECT subdivision_id::text, country_id::text, iso_code, category, status, "
            "valid_from::text, valid_to::text, successor_subdivision_ids::text[] "
            "FROM reference.subdivision ORDER BY subdivision_id"
        ).fetchall()
        names = execute(
            "SELECT subdivision_id::text, locale_id::text, name "
            "FROM reference.subdivision_locale ORDER BY subdivision_id, locale_id"
        ).fetchall()
        aliases = execute(
            "SELECT subdivision_id::text, locale_id::text, alias "
            "FROM reference.subdivision_alias ORDER BY subdivision_id, locale_id, alias"
        ).fetchall()
        coverage = execute(
            "SELECT country_id::text, status, justification FROM reference.subdivision_coverage "
            "WHERE snapshot_version = (SELECT max(snapshot_version) "
            "FROM reference.subdivision_snapshot) ORDER BY country_id"
        ).fetchall()
        history = execute(HISTORICAL_CODES).fetchall()
        return CatalogState(
            subdivisions=tuple(_subdivision(row) for row in subdivisions),
            names=tuple(NameRecord(*row) for row in names),
            aliases=tuple(AliasRecord(*row) for row in aliases),
            coverage=tuple(CoverageRecord(*row) for row in coverage),
            historical_codes=tuple((code, subdivision_id) for code, subdivision_id in history),
        )

    def locale_catalog(self) -> LocaleCatalog:
        row = self._connection.execute(
            "SELECT max(snapshot_version) FROM reference.locale_snapshot"
        ).fetchone()
        locales = self._connection.execute(
            "SELECT locale_id::text, code, status FROM reference.locale ORDER BY code"
        ).fetchall()
        return LocaleCatalog(
            None if row is None else row[0], tuple(LocaleInfo(*item) for item in locales)
        )

    def country_catalog(self) -> CountryCatalog:
        versions = [
            row[0]
            for row in self._connection.execute(
                "SELECT snapshot_version FROM reference.country_snapshot ORDER BY snapshot_version"
            ).fetchall()
        ]
        countries = self._connection.execute(
            "SELECT country_id::text, alpha2, status FROM reference.country ORDER BY country_id"
        ).fetchall()
        return CountryCatalog(
            max(versions) if versions else None,
            frozenset(versions),
            tuple(CountryInfo(*row) for row in countries),
        )


def _subdivision(row: tuple[Any, ...]) -> SubdivisionRecord:
    return SubdivisionRecord(
        subdivision_id=row[0],
        country_id=row[1],
        iso_code=row[2],
        category=row[3],
        status=row[4],
        valid_from=row[5],
        valid_to=row[6],
        successor_subdivision_ids=tuple(sorted(row[7] or ())),
    )


class PostgresSubdivisionTransaction(PostgresCatalogView):
    def insert_snapshot(
        self,
        document: Mapping[str, Any],
        locale_snapshot_version: int,
        country_current_snapshot_version: int,
        policy_version: int,
        profile_version: int,
    ) -> None:
        self._connection.execute(
            "INSERT INTO reference.subdivision_snapshot (snapshot_version, content_digest, "
            "locale_snapshot_version, country_snapshot_version, "
            "country_current_snapshot_version, required_locales_version, "
            "selection_profile_version, provenance, artifact) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            [
                document["snapshot_version"],
                document["content_digest"],
                locale_snapshot_version,
                document["country_snapshot_version"],
                country_current_snapshot_version,
                policy_version,
                profile_version,
                Jsonb(document["provenance"]),
                Jsonb(document),
            ],
        )

    def insert_subdivisions(self, subdivisions: Sequence[SubdivisionRecord], version: int) -> None:
        with self._connection.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO reference.subdivision (subdivision_id, country_id, iso_code, "
                "category, status, valid_from, valid_to, successor_subdivision_ids, "
                "first_snapshot_version, codes_snapshot_version, last_changed_snapshot_version) "
                "VALUES (%s::uuid, %s::uuid, %s, %s, %s, %s::date, %s::date, %s::uuid[], "
                "%s, %s, %s)",
                [
                    (
                        s.subdivision_id,
                        s.country_id,
                        s.iso_code,
                        s.category,
                        s.status,
                        s.valid_from,
                        s.valid_to,
                        list(s.successor_subdivision_ids),
                        version,
                        version,
                        version,
                    )
                    for s in subdivisions
                ],
            )

    def update_subdivisions(self, subdivisions: Sequence[SubdivisionRecord], version: int) -> None:
        with self._connection.cursor() as cursor:
            cursor.executemany(
                "UPDATE reference.subdivision SET codes_snapshot_version = CASE WHEN "
                "iso_code IS DISTINCT FROM %(iso_code)s::text "
                "THEN %(version)s::bigint ELSE codes_snapshot_version END, "
                "iso_code = %(iso_code)s, category = %(category)s, status = %(status)s, "
                "valid_from = %(valid_from)s::date, valid_to = %(valid_to)s::date, "
                "successor_subdivision_ids = %(successors)s::uuid[], "
                "last_changed_snapshot_version = %(version)s::bigint "
                "WHERE subdivision_id = %(id)s::uuid",
                [
                    {
                        "id": s.subdivision_id,
                        "iso_code": s.iso_code,
                        "category": s.category,
                        "status": s.status,
                        "valid_from": s.valid_from,
                        "valid_to": s.valid_to,
                        "successors": list(s.successor_subdivision_ids),
                        "version": version,
                    }
                    for s in subdivisions
                ],
            )

    def record_recodings(self, recodings: Sequence[Recoding], version: int) -> None:
        with self._connection.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO reference.subdivision_recoding (subdivision_id, snapshot_version, "
                "previous_iso_code, new_iso_code, provenance) "
                "VALUES (%s::uuid, %s, %s, %s, %s)",
                [
                    (
                        item.subdivision_id,
                        version,
                        item.previous_code,
                        item.new_code,
                        Jsonb(item.provenance),
                    )
                    for item in recodings
                ],
            )

    def insert_names(self, names: Sequence[NameRecord]) -> None:
        with self._connection.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO reference.subdivision_locale (subdivision_id, locale_id, name, "
                "name_normalized) VALUES (%s::uuid, %s::uuid, %s, %s)",
                [(n.subdivision_id, n.locale_id, n.name, normalize_search(n.name)) for n in names],
            )

    def update_names(self, names: Sequence[NameRecord]) -> None:
        with self._connection.cursor() as cursor:
            cursor.executemany(
                "UPDATE reference.subdivision_locale SET name = %s, name_normalized = %s "
                "WHERE subdivision_id = %s::uuid AND locale_id = %s::uuid",
                [(n.name, normalize_search(n.name), n.subdivision_id, n.locale_id) for n in names],
            )

    def insert_aliases(self, aliases: Sequence[AliasRecord]) -> None:
        with self._connection.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO reference.subdivision_alias (subdivision_id, locale_id, "
                "normalized_alias, alias) VALUES (%s::uuid, %s::uuid, %s, %s)",
                [
                    (a.subdivision_id, a.locale_id, normalize_search(a.alias), a.alias)
                    for a in aliases
                ],
            )

    def update_aliases(self, aliases: Sequence[AliasRecord]) -> None:
        with self._connection.cursor() as cursor:
            cursor.executemany(
                "UPDATE reference.subdivision_alias SET alias = %s WHERE subdivision_id = "
                "%s::uuid AND locale_id = %s::uuid AND normalized_alias = %s",
                [
                    (a.alias, a.subdivision_id, a.locale_id, normalize_search(a.alias))
                    for a in aliases
                ],
            )

    def insert_coverage(self, coverage: Sequence[CoverageRecord], version: int) -> None:
        with self._connection.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO reference.subdivision_coverage (snapshot_version, country_id, "
                "status, justification) VALUES (%s, %s::uuid, %s, %s)",
                [(version, c.country_id, c.status, c.justification) for c in coverage],
            )

    def refresh_search_index(self, subdivision_ids: Sequence[str]) -> None:
        if not subdivision_ids:
            return
        self._connection.execute(
            "UPDATE reference.subdivision s SET "
            "names_text = coalesce((SELECT string_agg(chr(31) || nl.name_normalized || chr(31), "
            "'' ORDER BY nl.locale_id) FROM reference.subdivision_locale nl "
            "WHERE nl.subdivision_id = s.subdivision_id), ''), "
            "aliases_text = coalesce((SELECT string_agg(chr(31) || a.normalized_alias || chr(31), "
            "'' ORDER BY a.normalized_alias) FROM reference.subdivision_alias a "
            "WHERE a.subdivision_id = s.subdivision_id), ''), "
            "sort_names = coalesce((SELECT jsonb_object_agg(nl.locale_id::text, "
            "nl.name_normalized) FROM reference.subdivision_locale nl "
            "WHERE nl.subdivision_id = s.subdivision_id), '{}'::jsonb) "
            "WHERE s.subdivision_id = ANY(%s::uuid[])",
            [list(subdivision_ids)],
        )

    def touch_subdivisions(self, subdivision_ids: Sequence[str], version: int) -> None:
        if not subdivision_ids:
            return
        self._connection.execute(
            "UPDATE reference.subdivision SET last_changed_snapshot_version = %s "
            "WHERE subdivision_id = ANY(%s::uuid[])",
            [version, list(subdivision_ids)],
        )

    def check_constraints(self) -> None:
        self._connection.execute("SET CONSTRAINTS ALL IMMEDIATE")
