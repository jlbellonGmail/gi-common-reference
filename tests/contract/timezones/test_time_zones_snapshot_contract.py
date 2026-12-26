"""Contrato publicado/empaquetado del snapshot Time Zones."""

import json
import tomllib
from importlib import resources
from pathlib import Path
from typing import Any

from gi_common_reference.timezones.domain.digest import content_digest_matches
from gi_common_reference.timezones.infrastructure.snapshot_reader import (
    SCHEMA_PACKAGE,
    SCHEMA_RESOURCE,
    load_snapshot_schema,
    read_snapshot_document,
)
from tests.fixtures.timezones import (
    EXAMPLE,
    build_snapshot,
    localizations_default,
    provenance_default,
)

ROOT = Path(__file__).resolve().parents[3]
PUBLISHED = ROOT / "contracts" / SCHEMA_RESOURCE


def test_packaged_and_published_schemas_are_equivalent() -> None:
    resource = resources.files(SCHEMA_PACKAGE).joinpath(SCHEMA_RESOURCE)
    published = json.loads(PUBLISHED.read_text("utf-8"))
    assert json.loads(resource.read_text("utf-8")) == published
    assert load_snapshot_schema() == published


def test_the_published_example_is_valid_sealed_and_non_production() -> None:
    document = read_snapshot_document(EXAMPLE)
    assert content_digest_matches(document)
    assert json.loads(EXAMPLE.read_text(encoding="utf-8")) == build_snapshot()
    assert document["provenance"]["unresolved_conflicts"] == []
    assert all(
        "sintético" in s["name"] or "no productivo" in s["location"]
        for s in document["provenance"]["sources"]
    )
    assert document["localizations"] == localizations_default()


def test_build_declares_schema_as_package_data() -> None:
    pyproject: dict[str, Any] = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))
    package_data = pyproject["tool"]["setuptools"]["package-data"]
    assert SCHEMA_RESOURCE in package_data[SCHEMA_PACKAGE]


def test_provenance_may_record_the_alias_exceptions(tmp_path: Path) -> None:
    """CA-14: PREP declara sus excepciones de alias sin que el schema rechace el documento."""
    provenance = provenance_default()
    provenance["alias_exceptions"] = {
        "retargeted": [{"alias": "A/B", "source_target": "C/D", "published_target": "E/F"}],
        "withheld": [{"alias": "G/H", "source_target": "C/D"}],
    }
    path = tmp_path / "snapshot.json"
    path.write_text(json.dumps(build_snapshot(provenance=provenance)), encoding="utf-8")

    assert (
        read_snapshot_document(path)["provenance"]["alias_exceptions"]
        == provenance["alias_exceptions"]
    )
