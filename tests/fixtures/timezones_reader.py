"""Lector en memoria de Time Zones para pruebas unitarias de consultas."""

from collections.abc import Sequence
from typing import Any

from gi_common_reference.timezones.domain.catalog import incoming_from
from gi_common_reference.timezones.domain.model import Publication
from gi_common_reference.timezones.domain.ports import TimeZoneView


class InMemoryTimeZoneReader:
    def __init__(
        self,
        document: dict[str, Any] | None,
        *,
        locale_ids: set[str],
        country_ids: set[str],
    ) -> None:
        self._document = document
        self._created = document is not None
        self._locale_ids = locale_ids
        self._country_ids = country_ids
        if document is not None:
            incoming = incoming_from(document)
            self._version: int | None = incoming.snapshot_version
            self._timezones = incoming.timezones
            self._aliases = incoming.aliases
            self._associations = incoming.associations
            self._localizations = incoming.localizations
            self._publication: Publication | None = Publication(
                incoming.snapshot_version,
                incoming.tzdb,
                incoming.provenance,
                incoming.locale_snapshot_version,
                incoming.country_snapshot_version,
            )
        else:
            self._version = None
            self._timezones = ()
            self._aliases = ()
            self._associations = ()
            self._localizations = ()
            self._publication = None

    def session(self) -> Any:
        return _Session(self)


class _Session:
    def __init__(self, reader: InMemoryTimeZoneReader) -> None:
        self._reader = reader

    def __enter__(self) -> "_Session":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def snapshot_version(self) -> int | None:
        return self._reader._version

    def publication(self) -> Publication | None:
        return self._reader._publication

    def locale_exists(self, locale_id: str) -> bool:
        return locale_id in self._reader._locale_ids

    def country_exists(self, country_id: str) -> bool:
        return country_id in self._reader._country_ids

    def timezone_by_id(self, timezone_id: str, locale_id: str | None) -> TimeZoneView | None:
        record = next((r for r in self._reader._timezones if r.timezone_id == timezone_id), None)
        return None if record is None else self._view(record, locale_id)

    def timezone_by_identifier(
        self, identifier: str, locale_id: str | None
    ) -> tuple[str, TimeZoneView] | None:
        canonical = next(
            (r for r in self._reader._timezones if r.iana_name.lower() == identifier.lower()),
            None,
        )
        if canonical is not None:
            return "canonical", self._view(canonical, locale_id)
        alias = next(
            (a for a in self._reader._aliases if a.alias.lower() == identifier.lower()),
            None,
        )
        if alias is None:
            return None
        record = next(r for r in self._reader._timezones if r.timezone_id == alias.timezone_id)
        return "alias", self._view(record, locale_id)

    def timezones(
        self,
        *,
        query: str | None,
        country_id: str | None,
        locale_id: str | None,
        include_inactive: bool,
    ) -> Sequence[TimeZoneView]:
        chosen = [
            r
            for r in self._reader._timezones
            if (include_inactive or r.status == "active")
            and (
                country_id is None
                or any(
                    a.timezone_id == r.timezone_id and a.country_id == country_id
                    for a in self._reader._associations
                )
            )
        ]
        return [self._view(r, locale_id) for r in chosen]

    def _view(self, record: Any, locale_id: str | None) -> TimeZoneView:
        aliases = tuple(
            sorted(a.alias for a in self._reader._aliases if a.timezone_id == record.timezone_id)
        )
        countries = tuple(
            sorted(
                a.country_id
                for a in self._reader._associations
                if a.timezone_id == record.timezone_id
            )
        )
        localization = next(
            (
                loc
                for loc in self._reader._localizations
                if loc.timezone_id == record.timezone_id and loc.locale_id == locale_id
            ),
            None,
        )
        if localization is not None:
            return TimeZoneView(
                record,
                aliases,
                countries,
                localization.label,
                localization.source,
                False,
                localization.search_terms,
            )
        return TimeZoneView(
            record,
            aliases,
            countries,
            record.iana_name,
            None,
            locale_id is not None,
            (),
        )
