"""Consultas de solo lectura, búsqueda tolerante, fallback y resolución de alias."""

from collections.abc import Sequence
from typing import Any

from gi_common_reference.timezones.application.queries import (
    LookupStatus,
    get_publication,
    get_timezone_by_id,
    list_timezones,
    list_timezones_by_country,
    normalize_text,
    resolve_identifier,
)
from tests.fixtures.countries import country_id
from tests.fixtures.regions import EN, ES, FR
from tests.fixtures.timezones import build_snapshot, timezone_id, timezones_default
from tests.fixtures.timezones_reader import InMemoryTimeZoneReader

GHOST = "00000000-0000-4000-8000-000000000000"


class FakeRuntime:
    def __init__(self, unavailable: set[str] | None = None) -> None:
        self.unavailable = unavailable or set()

    @property
    def engine(self) -> str:
        return "fake-runtime"

    def tzdb_version(self, iana_names: Sequence[str] = ()) -> str | None:
        return "2026e-fake"

    def available(self, iana_name: str) -> bool:
        return iana_name not in self.unavailable


_DEFAULT = object()


def reader(document: Any = _DEFAULT) -> InMemoryTimeZoneReader:
    chosen = build_snapshot() if document is _DEFAULT else document
    return InMemoryTimeZoneReader(
        chosen,
        locale_ids={EN, ES, FR},
        country_ids={country_id("AR"), country_id("US"), country_id("CA")},
    )


def test_search_matches_canonical_and_alias_without_duplicates_and_orders_deterministically() -> (
    None
):
    result = list_timezones(reader(), q="new")
    assert result.status is LookupStatus.FOUND
    names = [item.record.iana_name for item in result.items]
    assert names == ["America/New_York"]
    eastern = list_timezones(reader(), q="us/eastern")
    assert [item.record.timezone_id for item in eastern.items] == [timezone_id("ny")]
    assert [item.record.iana_name for item in list_timezones(reader(), q="america").items] == [
        "America/Argentina/Buenos_Aires",
        "America/Los_Angeles",
        "America/New_York",
        "America/Toronto",
    ]


def test_search_is_accent_and_case_tolerant_and_uses_locale_label_terms() -> None:
    assert normalize_text("Nueva YORK") == "nueva york"
    result = list_timezones(reader(), q="NUEVA york", locale_id=ES)
    assert [item.record.iana_name for item in result.items] == ["America/New_York"]
    assert result.items[0].label == "Hora del Este"
    assert result.items[0].label_source == "sintético (no CLDR)"
    argentina = list_timezones(reader(), q="hora de argentina", locale_id=ES).items[0]
    assert argentina.record.iana_name == "America/Argentina/Buenos_Aires"
    assert argentina.label == "Hora de Argentina" and argentina.label_fallback is False
    assert list_timezones(reader(), q="zzz-no-existe").items == ()


def test_country_filter_and_list_by_country_and_zone_without_country() -> None:
    filtered = list_timezones(reader(), country_id=country_id("US"))
    assert [i.record.iana_name for i in filtered.items] == [
        "America/Los_Angeles",
        "America/New_York",
    ]
    by_country = list_timezones_by_country(reader(), country_id("CA"))
    assert [i.record.iana_name for i in by_country.items] == ["America/Toronto"]
    utc = get_timezone_by_id(reader(), timezone_id("utc"))
    assert utc.status is LookupStatus.FOUND and utc.item is not None
    assert utc.item.country_ids == ()
    assert utc.item.record.kind == "fixed_offset"
    invalid = list_timezones(reader(), country_id="bad")
    assert invalid.status is LookupStatus.INVALID and invalid.error == "invalid_country_id"
    missing = list_timezones(reader(), country_id=GHOST)
    assert missing.status is LookupStatus.NOT_FOUND and missing.error == "country_not_found"


def test_pagination_is_deterministic_and_validated() -> None:
    page1 = list_timezones(reader(), limit=3, offset=0)
    page2 = list_timezones(reader(), limit=3, offset=3)
    assert page1.total == 8 and len(page1.items) == 3 and len(page2.items) == 3
    combined = [i.record.iana_name for i in page1.items] + [i.record.iana_name for i in page2.items]
    assert combined == [i.record.iana_name for i in list_timezones(reader(), limit=8).items][:6]
    for kwargs, code in (
        ({"limit": 0}, "invalid_limit"),
        ({"limit": 201}, "invalid_limit"),
        ({"offset": -1}, "invalid_offset"),
        ({"q": "   "}, "invalid_query"),
    ):
        result = list_timezones(reader(), **kwargs)
        assert result.status is LookupStatus.INVALID and result.error == code


def test_resolve_distinguishes_identifier_and_target_and_rejects_unknown() -> None:
    canonical = resolve_identifier(reader(), "America/New_York")
    assert canonical.status is LookupStatus.FOUND and canonical.item is not None
    assert canonical.item.match == "canonical"
    assert canonical.item.identifier == "America/New_York"
    assert canonical.item.timezone.record.iana_name == "America/New_York"
    alias = resolve_identifier(reader(), "us/eastern")
    assert alias.status is LookupStatus.FOUND and alias.item is not None
    assert alias.item.match == "alias"
    assert alias.item.identifier == "us/eastern"
    assert alias.item.timezone.record.timezone_id == timezone_id("ny")
    assert alias.item.timezone.record.iana_name == "America/New_York"
    unknown = resolve_identifier(reader(), "Mars/Olympus")
    assert unknown.status is LookupStatus.NOT_FOUND and unknown.error == "identifier_not_found"
    invalid = resolve_identifier(reader(), "bad name")
    assert invalid.status is LookupStatus.INVALID and invalid.error == "invalid_identifier"


def test_get_by_id_errors_and_locale_fallback() -> None:
    fallback = get_timezone_by_id(reader(), timezone_id("ba"), locale_id=EN)
    assert fallback.status is LookupStatus.FOUND and fallback.item is not None
    assert fallback.item.label == "America/Argentina/Buenos_Aires"
    assert fallback.item.label_fallback is True and fallback.item.label_source is None
    localized = get_timezone_by_id(reader(), timezone_id("ba"), locale_id=ES)
    assert localized.item is not None and localized.item.label == "Hora de Argentina"
    assert localized.item.label_fallback is False
    plain = get_timezone_by_id(reader(), timezone_id("ba"))
    assert plain.item is not None and plain.item.label_fallback is False
    assert get_timezone_by_id(reader(), "bad").error == "invalid_timezone_id"
    assert get_timezone_by_id(reader(), GHOST).error == "timezone_not_found"
    assert (
        get_timezone_by_id(reader(), timezone_id("ba"), locale_id="bad").error
        == "invalid_locale_id"
    )
    assert (
        get_timezone_by_id(reader(), timezone_id("ba"), locale_id=GHOST).error == "unknown_locale"
    )


def test_publication_metadata_and_runtime_compatibility() -> None:
    ok = get_publication(reader(), FakeRuntime())
    assert ok.catalog_snapshot_version == 1 and ok.tzdb_version == "2025b"
    assert ok.tzdb_profile == "tzdb-iana-v1" and len(ok.tzdb_files) == 4
    assert ok.engine == "fake-runtime" and ok.compatible is True
    missing = get_publication(reader(), FakeRuntime({"Asia/Kolkata"}))
    assert missing.compatible is False and missing.unavailable_zones == ("Asia/Kolkata",)
    empty = reader(None)
    result = get_publication(empty, FakeRuntime())
    assert result.snapshot_version is None and result.catalog_snapshot_version is None


def test_runtime_tzdb_version_is_asked_for_the_published_zones() -> None:
    class RecordingRuntime(FakeRuntime):
        asked: tuple[str, ...] = ()

        def tzdb_version(self, iana_names: Sequence[str] = ()) -> str | None:
            self.asked = tuple(iana_names)
            return None

    runtime = RecordingRuntime()
    assert get_publication(reader(), runtime).runtime_tzdb_version is None
    assert sorted(runtime.asked) == sorted(z["iana_name"] for z in timezones_default())
