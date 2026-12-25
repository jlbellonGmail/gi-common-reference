"""Índice de un release de PREP (`catalogs/index.json`) y verificación de sus archivos (RF-2, RF-3).

El índice declara, por catálogo, una lista de versiones con `version`, `file` (ruta relativa a la
raíz de PREP, que empieza por `catalogs/`) y `sha256` (`sha256:` + hex). Aquí solo se verifica que
los bytes de cada archivo sean los publicados; el contenido lo valida la CLI de cada catálogo.

Un release declara todos los catálogos del grafo salvo los de `OPTIONAL_CATALOGS`, que puede omitir.
"""

import hashlib
import json
import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

INDEX = "index.json"
ROOT_FOLDER = "catalogs"
SHA256 = re.compile(r"^sha256:[0-9a-f]{64}$")
# Catálogos del grafo que un release todavía puede no declarar. Es el único lugar donde se decide la
# opcionalidad: no sale del grafo ni cambia con `--graph`. `timezones` es opcional hasta que PREP lo
# publique (etapa E3, spec 010 RF-24); en ese momento se quita de aquí.
OPTIONAL_CATALOGS = frozenset({"timezones"})


class ReleaseError(Exception):
    """El release no se puede usar tal como está; `problems` lista cada causa (error operativo)."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


@dataclass(frozen=True)
class SnapshotEntry:
    catalog: str
    version: int
    path: Path
    sha256: str
    assets: str | None = None  # carpeta de assets declarada (banderas de Countries)


@dataclass(frozen=True)
class Release:
    directory: Path
    entries: Mapping[str, tuple[SnapshotEntry, ...]]  # versiones ascendentes por catálogo
    omitted: tuple[str, ...] = ()  # opcionales que el índice no declara, en el orden del grafo


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return "sha256:" + digest.hexdigest()


def _inside(directory: Path, declared: object) -> Path | None:
    """La ruta declarada (`catalogs/…`) dentro de `directory`, o `None` si no es segura."""
    if not isinstance(declared, str) or not declared or "\\" in declared:
        return None
    relative = PurePosixPath(declared)
    parts = relative.parts
    if relative.is_absolute() or len(parts) < 2 or parts[0] != ROOT_FOLDER:
        return None
    if any(part in ("", ".", "..") or ":" in part for part in parts):
        return None
    return directory.joinpath(*parts[1:])


def _entries(
    directory: Path, catalog: str, versions: object, problems: list[str]
) -> tuple[SnapshotEntry, ...]:
    if not isinstance(versions, list) or not versions:
        problems.append(f"{catalog}: el índice no declara ninguna versión")
        return ()
    found: list[SnapshotEntry] = []
    for item in versions:
        where = f"{catalog}: entrada {item.get('version') if isinstance(item, dict) else item!r}"
        if not isinstance(item, dict):
            problems.append(f"{where}: no es un objeto")
            continue
        version = item.get("version")
        if not isinstance(version, int) or isinstance(version, bool) or version < 1:
            problems.append(f"{where}: `version` debe ser un entero positivo")
            continue
        where = f"{catalog} v{version}"
        path = _inside(directory, item.get("file"))
        if path is None:
            problems.append(f"{where}: `file` debe ser una ruta relativa segura bajo catalogs/")
            continue
        declared = item.get("sha256")
        if not isinstance(declared, str) or not SHA256.match(declared):
            problems.append(f"{where}: `sha256` debe tener la forma sha256:<64 hex>")
            continue
        assets = item.get("assets")
        found.append(
            SnapshotEntry(
                catalog, version, path, declared, assets if isinstance(assets, str) else None
            )
        )
    versions_seen = [entry.version for entry in found]
    if len(set(versions_seen)) != len(versions_seen):
        problems.append(f"{catalog}: el índice repite una versión")
    return tuple(sorted(found, key=lambda entry: entry.version))


def read_release(directory: Path, catalogs: Collection[str]) -> Release:
    """Lee y valida el índice y verifica el sha256 de cada snapshot, sin tocar la base.

    `catalogs` son los módulos del grafo: el índice debe declarar esos y ningún otro; solo puede
    faltar uno de `OPTIONAL_CATALOGS`, que queda en `Release.omitted`. Uno opcional declarado se
    valida como cualquiera. Si hay cualquier problema lanza `ReleaseError` con todos ellos.
    """
    index_path = directory / INDEX
    try:
        document: Any = json.loads(index_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ReleaseError([f"no existe {index_path}"]) from None
    except (OSError, UnicodeDecodeError) as error:
        raise ReleaseError([f"no se pudo leer {index_path}: {type(error).__name__}"]) from None
    except json.JSONDecodeError as error:
        raise ReleaseError([f"{index_path} no es JSON válido: {error}"]) from None

    declared = document.get("catalogs") if isinstance(document, dict) else None
    if not isinstance(declared, dict):
        raise ReleaseError([f"{index_path}: falta el objeto `catalogs`"])

    problems: list[str] = []
    for missing in sorted(set(catalogs) - set(declared) - OPTIONAL_CATALOGS):
        problems.append(f"el índice no declara el catálogo {missing} (un release es completo)")
    for unknown in sorted(set(declared) - set(catalogs)):
        problems.append(f"el índice declara {unknown}, que no está en el grafo de dependencias")

    entries = {
        catalog: _entries(directory, catalog, declared[catalog], problems)
        for catalog in catalogs
        if catalog in declared
    }
    for catalog_entries in entries.values():
        for entry in catalog_entries:
            label = f"{entry.catalog} v{entry.version}"
            try:
                actual = sha256_of(entry.path)
            except FileNotFoundError:
                problems.append(f"{label}: no existe {entry.path}")
                continue
            except OSError as error:
                problems.append(f"{label}: no se pudo leer {entry.path}: {type(error).__name__}")
                continue
            if actual != entry.sha256:
                problems.append(
                    f"{label}: el sha256 de {entry.path.name} no coincide con el índice "
                    f"(índice {entry.sha256}, archivo {actual})"
                )
    if problems:
        raise ReleaseError(problems)
    return Release(directory, entries, tuple(c for c in catalogs if c not in declared))
