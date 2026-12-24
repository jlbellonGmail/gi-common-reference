"""T1: el orden de incorporación sale del grafo de dependencias (RF-4, CA-6)."""

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from gi_common_reference.release.graph import (
    GraphError,
    default_graph_path,
    load_graph,
    parse_graph,
)
from tests.unit.release.helpers import GRAPH_PATH, ORDER


def graph() -> dict[str, Any]:
    document: dict[str, Any] = json.loads(GRAPH_PATH.read_text("utf-8"))
    return copy.deepcopy(document)


def test_the_repository_graph_gives_the_documented_order_and_clis() -> None:
    nodes = load_graph(default_graph_path())
    assert default_graph_path() == GRAPH_PATH
    assert tuple(node.name for node in nodes) == ORDER
    assert all(node.cli == f"gi_common_reference.{node.name}.interfaces.cli" for node in nodes)
    assert dict((n.name, n.depends_on) for n in nodes)["currencies"] == ("locales", "countries")
    assert dict((n.name, n.depends_on) for n in nodes)["subdivisions"] == ("locales", "countries")


def test_another_valid_order_in_the_graph_changes_the_order() -> None:
    document = graph()
    document["incorporationOrder"] = [
        "locales",
        "units",
        "regions",
        "countries",
        "subdivisions",
        "currencies",
        "timezones",
    ]
    assert [n.name for n in parse_graph(document)] == document["incorporationOrder"]


def test_a_dependency_after_its_dependent_is_refused() -> None:
    document = graph()
    document["incorporationOrder"] = [
        "locales",
        "countries",
        "regions",
        "subdivisions",
        "currencies",
        "units",
        "timezones",
    ]
    with pytest.raises(GraphError, match="countries depende de regions"):
        parse_graph(document)


def test_a_cycle_is_refused() -> None:
    document = graph()
    document["modules"]["locales"]["dependsOn"] = ["units"]
    with pytest.raises(GraphError, match="locales depende de units"):
        parse_graph(document)


def test_a_self_dependency_is_refused() -> None:
    document = graph()
    document["modules"]["units"]["dependsOn"] = ["units"]
    with pytest.raises(GraphError, match="units depende de units"):
        parse_graph(document)


def test_an_unknown_dependency_is_refused() -> None:
    document = graph()
    document["modules"]["units"]["dependsOn"] = ["languages"]
    with pytest.raises(GraphError, match="no está en el grafo"):
        parse_graph(document)


@pytest.mark.parametrize(
    "order",
    [
        ["locales", "regions", "countries", "currencies"],
        ["locales", "regions", "countries", "currencies", "units", "units"],
        ["locales", "regions", "countries", "currencies", "units", "extra"],
        "locales",
    ],
)
def test_the_order_must_name_each_module_once(order: object) -> None:
    document = graph()
    document["incorporationOrder"] = order
    with pytest.raises(GraphError):
        parse_graph(document)


@pytest.mark.parametrize(
    "cli",
    ["os", "gi_common_reference.bootstrap", "gi_common_reference.units.interfaces.http", None],
)
def test_only_catalog_clis_of_this_package_can_be_run(cli: object) -> None:
    document = graph()
    document["modules"]["units"]["cli"] = cli
    with pytest.raises(GraphError, match="`cli` debe ser"):
        parse_graph(document)


def test_a_missing_or_invalid_graph_file_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(GraphError, match="indicar --graph"):
        load_graph(tmp_path / "missing.json")
    (tmp_path / "graph.json").write_text("{", encoding="utf-8")
    with pytest.raises(GraphError, match="no es JSON válido"):
        load_graph(tmp_path / "graph.json")
    with pytest.raises(GraphError):
        parse_graph([])
