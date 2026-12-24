"""Release sintético en disco para las pruebas de 007 (sin base de datos)."""

import hashlib
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
GRAPH_PATH = ROOT / "docs" / "dependency-graph.json"
ORDER = (
    "locales",
    "regions",
    "countries",
    "subdivisions",
    "currencies",
    "units",
    "timezones",
)


def sha256_of(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def write_release(
    directory: Path,
    versions: dict[str, tuple[int, ...]] | None = None,
    *,
    extra: dict[str, Any] | None = None,
) -> Path:
    """`directory/catalogs/` con un archivo por catálogo y versión y su `index.json`."""
    versions = versions or {name: (1,) for name in ORDER}
    catalogs = directory / "catalogs"
    index: dict[str, list[dict[str, Any]]] = {}
    for name, numbers in versions.items():
        index[name] = []
        for number in numbers:
            relative = f"catalogs/{name}/{name}-snapshot.v{number}.json"
            path = directory / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            data = json.dumps({"catalog": name, "snapshot_version": number}).encode()
            path.write_bytes(data)
            entry: dict[str, Any] = {"version": number, "file": relative, "sha256": sha256_of(data)}
            if name == "countries":
                entry["assets"] = f"catalogs/countries/country-snapshot.v{number}.flags"
            index[name].append(entry)
    document = {"catalogs": index, **(extra or {})}
    (catalogs / "index.json").write_text(json.dumps(document), encoding="utf-8")
    return catalogs
