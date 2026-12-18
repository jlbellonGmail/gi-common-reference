"""Adaptador del motor temporal existente: stdlib `zoneinfo` (tzdb del runtime)."""

import importlib.metadata
from functools import cache
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones


class ZoneInfoRuntime:
    """Consulta disponibilidad de zonas en el runtime; no convierte ni calcula offsets."""

    @property
    def engine(self) -> str:
        return "python-zoneinfo"

    @property
    def tzdb_version(self) -> str | None:
        try:
            return importlib.metadata.version("tzdata")
        except importlib.metadata.PackageNotFoundError:
            return None

    @property
    def available_zones(self) -> frozenset[str]:
        return _available_zones()

    def available(self, iana_name: str) -> bool:
        try:
            ZoneInfo(iana_name)
        except (ZoneInfoNotFoundError, ValueError):
            return False
        return True


@cache
def _available_zones() -> frozenset[str]:
    return frozenset(available_timezones())
