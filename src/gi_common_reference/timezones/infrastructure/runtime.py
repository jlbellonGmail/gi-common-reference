"""Adaptador del motor temporal existente: stdlib `zoneinfo` (tzdb del runtime)."""

import importlib
from functools import cache
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones


class ZoneInfoRuntime:
    """Consulta disponibilidad de zonas en el runtime; no convierte ni calcula offsets."""

    @property
    def engine(self) -> str:
        return "python-zoneinfo"

    @property
    def tzdb_version(self) -> str | None:
        """Edición IANA de la base tzdb del runtime si el paquete `tzdata` la expone."""
        try:
            module = importlib.import_module("tzdata")
        except ImportError:
            return None
        edition = getattr(module, "IANA_VERSION", None)
        return edition if isinstance(edition, str) and edition else None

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
