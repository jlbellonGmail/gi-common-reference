"""Contrato con el motor temporal existente (stdlib zoneinfo).

Los valores esperados son reglas IANA de las zonas elegidas (fuente independiente del código de
este repositorio; ver specs/010-time-zones/brief.md §Motor temporal):
- America/New_York: 2024-11-03 01:30 local se repite (EDT -04:00 y EST -05:00);
  2024-03-10 02:30 local no existe (salto 02:00 -> 03:00).
- Asia/Kolkata: offset fijo +05:30 (hora fraccionaria).
- Pacific/Kiritimati (+14:00) y Pacific/Pago_Pago (-11:00): cruce de fecha.
- Recurrencia civil diaria 09:00 en America/New_York: 23 h el día de inicio DST y 25 h el de fin.
"""

import importlib
import sys
import zoneinfo
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, time, timedelta
from importlib import resources
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pytest

from gi_common_reference.timezones.infrastructure import runtime as runtime_module
from gi_common_reference.timezones.infrastructure.runtime import ZoneInfoRuntime

tzdata = importlib.import_module("tzdata")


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
    runtime = ZoneInfoRuntime()
    assert runtime.engine == "python-zoneinfo"
    assert runtime.available("America/Argentina/Buenos_Aires") is True
    assert runtime.available("Etc/GMT+3") is True
    assert runtime.available("Not/AZone") is False
    with pytest.raises(ZoneInfoNotFoundError):
        ZoneInfo("Not/AZone")


SystemTree = Callable[..., str]


@pytest.fixture
def system_tree(tmp_path: Path) -> Iterator[SystemTree]:
    """Crea árboles tzdb de sistema sintéticos y los pone en `TZPATH`, en orden de creación."""
    original = zoneinfo.TZPATH
    trees: list[str] = []
    zoneinfo.reset_tzpath(to=[])

    def build(*zones: str, **files: str) -> str:
        root = tmp_path / f"zoneinfo{len(trees)}"
        for zone in zones:
            (root / zone).parent.mkdir(parents=True, exist_ok=True)
            (root / zone).write_bytes(b"TZif")  # basta con que exista: no se carga
        for name, text in files.items():
            (root / name.replace("__", ".").replace("VERSION_", "+VERSION")).write_text(
                text, encoding="utf-8"
            )
        trees.append(str(root))
        zoneinfo.reset_tzpath(to=trees)
        return str(root)

    yield build
    zoneinfo.reset_tzpath(to=original)


ZONES = ("America/New_York", "Asia/Kolkata")


def test_tzdb_version_without_system_data_is_the_package_edition(
    system_tree: SystemTree,
) -> None:
    runtime = ZoneInfoRuntime()
    assert runtime.tzdb_version(ZONES) == tzdata.IANA_VERSION
    assert runtime.tzdb_version() == tzdata.IANA_VERSION
    assert runtime.tzdb_version(ZONES) != tzdata.__version__


@pytest.mark.parametrize(
    "files",
    [{"tzdata__zi": "# version 2030z\nR x\n"}, {"VERSION_": "2030z\n"}],
    ids=["tzdata.zi", "+VERSION"],
)
def test_tzdb_version_with_system_data_is_the_system_edition_not_the_package(
    system_tree: SystemTree, files: dict[str, str]
) -> None:
    system_tree("Etc/UTC", *ZONES, **files)
    runtime = ZoneInfoRuntime()
    assert tzdata.IANA_VERSION != "2030z"
    assert runtime.tzdb_version(ZONES) == "2030z"
    assert runtime.tzdb_version() == "2030z"


@pytest.mark.parametrize(
    "files",
    [{}, {"tzdata__zi": "# version unknown\n"}, {"tzdata__zi": "R x\n"}],
    ids=["sin metadatos", "edición no IANA", "sin cabecera"],
)
def test_tzdb_version_is_null_when_system_data_does_not_declare_it(
    system_tree: SystemTree, files: dict[str, str]
) -> None:
    system_tree("Etc/UTC", *ZONES, **files)
    assert ZoneInfoRuntime().tzdb_version(ZONES) is None


def test_tzdb_version_follows_tzpath_order_and_is_null_for_mixed_sources(
    system_tree: SystemTree,
) -> None:
    system_tree("America/New_York", tzdata__zi="# version 2030a\n")
    system_tree(*ZONES, tzdata__zi="# version 2030b\n")
    runtime = ZoneInfoRuntime()
    assert runtime.tzdb_version(["America/New_York"]) == "2030a"
    assert runtime.tzdb_version(["Asia/Kolkata"]) == "2030b"
    assert runtime.tzdb_version(ZONES) is None


def test_tzdb_version_is_null_when_a_zone_falls_back_to_the_package(
    system_tree: SystemTree,
) -> None:
    system_tree("America/New_York", tzdata__zi="# version 2030z\n")
    runtime = ZoneInfoRuntime()
    assert runtime.tzdb_version(["America/New_York"]) == "2030z"
    assert runtime.tzdb_version(["Asia/Kolkata"]) == tzdata.IANA_VERSION
    assert runtime.tzdb_version(ZONES) is None
    # una zona que ninguna fuente tiene no cuenta: ya figura en `unavailable_zones`
    assert runtime.tzdb_version(["America/New_York", "Not/AZone"]) == "2030z"


def test_each_system_edition_is_read_once_per_call_and_never_cached_between_calls(
    system_tree: SystemTree, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = system_tree(*ZONES, tzdata__zi="# version 2030a\n")
    read: list[str] = []
    original = runtime_module._system_edition

    def counting(directory: str) -> str | None:
        read.append(directory)
        return original(directory)

    monkeypatch.setattr(runtime_module, "_system_edition", counting)
    runtime = ZoneInfoRuntime()
    assert runtime.tzdb_version(ZONES) == "2030a"
    assert read == [root]
    Path(root, "tzdata.zi").write_text("# version 2030b\n", encoding="utf-8")
    assert runtime.tzdb_version(ZONES) == "2030b"
    assert read == [root, root]


def test_tzdb_version_loads_only_one_package_zone_per_call(
    system_tree: SystemTree, monkeypatch: pytest.MonkeyPatch
) -> None:
    loaded: list[str] = []
    runtime = ZoneInfoRuntime()
    original = runtime.available

    def counting(iana_name: str) -> bool:
        loaded.append(iana_name)
        return original(iana_name)

    monkeypatch.setattr(runtime, "available", counting)
    assert runtime.tzdb_version(["Not/AZone", *ZONES]) == tzdata.IANA_VERSION
    assert loaded == ["Not/AZone", ZONES[0]]


def test_tzdb_version_is_null_without_system_data_nor_package(
    system_tree: SystemTree, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(sys.modules, "tzdata", None)  # el import falla
    assert ZoneInfoRuntime().tzdb_version(ZONES) is None


def test_the_pinned_tzdata_package_keeps_cuba_on_daylight_time_after_november_2026() -> None:
    """tzdata 2026f (paquete 2026.6): Cuba no atrasa el reloj el 2026-11-01 y sigue en -04.

    Lee los datos del paquete, no los del sistema: en Linux `zoneinfo` preferiría los del sistema.
    """
    data = resources.files("tzdata.zoneinfo.America").joinpath("Havana")
    with data.open("rb") as stream:
        havana = ZoneInfo.from_file(stream, key="America/Havana")

    assert datetime(2026, 11, 15, 12, tzinfo=havana).utcoffset() == timedelta(hours=-4)
