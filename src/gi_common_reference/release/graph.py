"""Grafo de dependencias entre catálogos (`docs/dependency-graph.json`, spec 006) (RF-4).

El orden de incorporación sale del grafo, no del código: se usa `incorporationOrder` después de
comprobar que es un orden topológico de `dependsOn` (cada dependencia antes que su dependiente, sin
ciclos ni módulos desconocidos). De cada módulo se toma también el módulo de su CLI.
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Solo se ejecutan CLIs de catálogos de este paquete (el nombre llega de un archivo).
CLI_MODULE = re.compile(r"^gi_common_reference\.[a-z_]+\.interfaces\.cli$")
CATALOG_NAME = re.compile(r"^[a-z_]+$")


class GraphError(Exception):
    """El grafo no se encuentra o no es válido (error operativo)."""


@dataclass(frozen=True)
class CatalogNode:
    name: str
    cli: str
    depends_on: tuple[str, ...]


def default_graph_path() -> Path:
    """`docs/dependency-graph.json` de la copia del repositorio que contiene este paquete."""
    return Path(__file__).resolve().parents[3] / "docs" / "dependency-graph.json"


def parse_graph(document: Any) -> tuple[CatalogNode, ...]:
    """Los catálogos en orden de incorporación, validado contra `dependsOn`."""
    if not isinstance(document, dict):
        raise GraphError("el grafo debe ser un objeto JSON")
    modules, order = document.get("modules"), document.get("incorporationOrder")
    if not isinstance(modules, dict) or not modules:
        raise GraphError("el grafo no declara `modules`")
    if not isinstance(order, list) or not all(isinstance(name, str) for name in order):
        raise GraphError("el grafo no declara `incorporationOrder` como lista de nombres")
    if len(set(order)) != len(order) or set(order) != set(modules):
        raise GraphError("`incorporationOrder` debe nombrar cada módulo del grafo una sola vez")

    nodes: list[CatalogNode] = []
    for position, name in enumerate(order):
        info = modules[name]
        if not CATALOG_NAME.match(name) or not isinstance(info, dict):
            raise GraphError(f"módulo inválido en el grafo: {name!r}")
        cli, depends = info.get("cli"), info.get("dependsOn")
        if not isinstance(cli, str) or not CLI_MODULE.match(cli):
            raise GraphError(
                f"{name}: `cli` debe ser gi_common_reference.<catálogo>.interfaces.cli"
            )
        if not isinstance(depends, list) or not all(isinstance(d, str) for d in depends):
            raise GraphError(f"{name}: `dependsOn` debe ser una lista de nombres")
        for dependency in depends:
            if dependency not in modules:
                raise GraphError(f"{name} depende de {dependency}, que no está en el grafo")
            if order.index(dependency) >= position:
                raise GraphError(
                    f"`incorporationOrder` no respeta `dependsOn`: {name} depende de "
                    f"{dependency}, que va después (o es un ciclo)"
                )
        nodes.append(CatalogNode(name, cli, tuple(depends)))
    return tuple(nodes)


def load_graph(path: Path) -> tuple[CatalogNode, ...]:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise GraphError(
            f"no existe el grafo de dependencias {path}: ejecutar desde una copia del "
            "repositorio o indicar --graph"
        ) from None
    except (OSError, UnicodeDecodeError) as error:
        raise GraphError(f"no se pudo leer {path}: {type(error).__name__}") from None
    except json.JSONDecodeError as error:
        raise GraphError(f"{path} no es JSON válido: {error}") from None
    return parse_graph(document)
