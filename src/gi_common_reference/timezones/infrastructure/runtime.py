"""Adaptador del motor temporal existente: stdlib `zoneinfo` (tzdb del runtime)."""

import importlib
import os
import re
import zoneinfo
from collections.abc import Sequence

_EDITION = re.compile(r"\d{4}[a-z]+")
# Archivos con los que una instalación tzdb declara su edición: (nombre, prefijo de la 1.ª línea).
_EDITION_FILES = (("tzdata.zi", "# version "), ("+VERSION", ""))
# Zona con la que se identifica la fuente cuando no hay zonas que consultar.
_PROBE_ZONE = "Etc/UTC"


class ZoneInfoRuntime:
    """Consulta disponibilidad y origen de zonas en el runtime; no convierte ni calcula offsets."""

    @property
    def engine(self) -> str:
        return "python-zoneinfo"

    def tzdb_version(self, iana_names: Sequence[str] = ()) -> str | None:
        """Edición IANA de la base tzdb que `zoneinfo` usa para `iana_names`, o None.

        Sigue el orden de `zoneinfo`: cada zona sale del primer directorio de `TZPATH` que la
        tenga y, si ninguno la tiene, del paquete `tzdata`. None si la fuente no declara su
        edición o si las zonas salen de ediciones distintas.

        Cada edición se lee una sola vez por llamada y no se guarda entre llamadas.
        """
        directories: set[str] = set()
        from_package = False
        for name in iana_names or (_PROBE_ZONE,):
            directory = _system_directory(name)
            if directory is not None:
                directories.add(directory)
            elif not from_package:
                # Con una zona del paquete ya alcanza: las demás no cambian el resultado.
                from_package = self.available(name)
        editions = {_system_edition(directory) for directory in directories}
        if from_package:
            editions.add(_package_edition())
        return editions.pop() if len(editions) == 1 else None

    def available(self, iana_name: str) -> bool:
        try:
            zoneinfo.ZoneInfo(iana_name)
        except (zoneinfo.ZoneInfoNotFoundError, ValueError):
            return False
        return True


def _system_directory(iana_name: str) -> str | None:
    for directory in zoneinfo.TZPATH:
        if os.path.isfile(os.path.join(directory, iana_name)):
            return directory
    return None


def _system_edition(directory: str) -> str | None:
    for filename, prefix in _EDITION_FILES:
        try:
            with open(os.path.join(directory, filename), encoding="utf-8") as stream:
                line = stream.readline().strip()
        except (OSError, UnicodeError):
            continue
        edition = line.removeprefix(prefix)
        if line.startswith(prefix) and _EDITION.fullmatch(edition):
            return edition
    return None


def _package_edition() -> str | None:
    try:
        module = importlib.import_module("tzdata")
    except ImportError:
        return None
    edition = getattr(module, "IANA_VERSION", None)
    return edition if isinstance(edition, str) and edition else None
