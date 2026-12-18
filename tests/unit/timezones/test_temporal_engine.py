"""Contrato con el motor temporal existente (stdlib zoneinfo).

Los valores esperados son reglas IANA de las zonas elegidas (fuente independiente del código de
este repositorio; ver specs/010-time-zones/brief.md §Motor temporal):
- America/New_York: 2024-11-03 01:30 local se repite (EDT -04:00 y EST -05:00);
  2024-03-10 02:30 local no existe (salto 02:00 -> 03:00).
- Asia/Kolkata: offset fijo +05:30 (hora fraccionaria).
- Pacific/Kiritimati (+14:00) y Pacific/Pago_Pago (-11:00): cruce de fecha.
- Recurrencia civil diaria 09:00 en America/New_York: 23 h el día de inicio DST y 25 h el de fin.
"""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pytest

from gi_common_reference.timezones.infrastructure.runtime import ZoneInfoRuntime


def test_fixed_tzdb_fixture_repeated_hour() -> None:
    zone = ZoneInfo("America/New_York")
    first = datetime(2024, 11, 3, 1, 30, tzinfo=zone, fold=0)
    second = datetime(2024, 11, 3, 1, 30, tzinfo=zone, fold=1)
    assert first.utcoffset() == timedelta(hours=-4)
    assert second.utcoffset() == timedelta(hours=-5)
    assert first.astimezone(UTC) == datetime(2024, 11, 3, 5, 30, tzinfo=UTC)
    assert second.astimezone(UTC) == datetime(2024, 11, 3, 6, 30, tzinfo=UTC)


def test_fixed_tzdb_fixture_nonexistent_hour() -> None:
    zone = ZoneInfo("America/New_York")
    naive = datetime(2024, 3, 10, 2, 30)
    assert naive.replace(tzinfo=zone, fold=0).utcoffset() == timedelta(hours=-5)
    assert naive.replace(tzinfo=zone, fold=1).utcoffset() == timedelta(hours=-4)
    roundtrip = (
        naive.replace(tzinfo=zone, fold=0).astimezone(UTC).astimezone(zone).replace(tzinfo=None)
    )
    assert roundtrip != naive  # la hora local inexistente no sobrevive al viaje


def test_fixed_tzdb_fixture_fractional_offset_and_date_crossing() -> None:
    kolkata = datetime(2024, 1, 15, 12, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
    assert kolkata.utcoffset() == timedelta(hours=5, minutes=30)
    kiribati = datetime(2024, 1, 1, 12, 0, tzinfo=ZoneInfo("Pacific/Kiritimati"))
    pago = datetime(2024, 1, 1, 12, 0, tzinfo=ZoneInfo("Pacific/Pago_Pago"))
    assert kiribati.date() == date(2024, 1, 1) and pago.date() == date(2024, 1, 1)
    assert kiribati.utcoffset() == timedelta(hours=14)
    assert pago.utcoffset() == timedelta(hours=-11)
    # El mismo instante UTC cae en días civiles distintos a ambos lados de la línea de fecha.
    instant = datetime(2024, 1, 1, 10, 0, tzinfo=UTC)
    assert instant.astimezone(ZoneInfo("Pacific/Kiritimati")).date() == date(2024, 1, 2)
    assert instant.astimezone(ZoneInfo("Pacific/Pago_Pago")).date() == date(2023, 12, 31)


def test_civil_recurrence_differs_from_absolute_duration_across_dst() -> None:
    zone = ZoneInfo("America/New_York")

    def local_to_utc(day: date, hour: int) -> datetime:
        local = datetime.combine(day, time(hour, 0), tzinfo=zone)
        return local.astimezone(UTC)

    spring = local_to_utc(date(2024, 3, 10), 9) - local_to_utc(date(2024, 3, 9), 9)
    fall = local_to_utc(date(2024, 11, 3), 9) - local_to_utc(date(2024, 11, 2), 9)
    assert spring == timedelta(hours=23)
    assert fall == timedelta(hours=25)
    assert timedelta(days=1) == timedelta(hours=24)


def test_zone_info_runtime_reports_engine_and_availability() -> None:
    import importlib

    tzdata = importlib.import_module("tzdata")
    runtime = ZoneInfoRuntime()
    assert runtime.engine == "python-zoneinfo"
    assert runtime.tzdb_version == getattr(tzdata, "IANA_VERSION", None)
    assert runtime.tzdb_version != getattr(tzdata, "__version__", runtime.tzdb_version)
    assert runtime.available("America/Argentina/Buenos_Aires") is True
    assert runtime.available("Etc/GMT+3") is True
    assert runtime.available("Not/AZone") is False
    with pytest.raises(ZoneInfoNotFoundError):
        ZoneInfo("Not/AZone")
