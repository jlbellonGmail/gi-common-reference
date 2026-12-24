"""Contrato del snapshot de Administrative Subdivisions (spec 009)."""

import json
import tomllib
from importlib import resources
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from gi_common_reference.subdivisions.domain.digest import content_digest_matches
from gi_common_reference.subdivisions.domain.ports import SnapshotFormatError
from gi_common_reference.subdivisions.infrastructure.policy_reader import (
    load_required_locales,
    load_selection_profile,
)
from gi_common_reference.subdivisions.infrastructure.snapshot_reader import (
    SCHEMA_PACKAGE,
    SCHEMA_RESOURCE,
    load_snapshot_schema,
    read_snapshot_document,
)
from tests.fixtures import subdivisions as fx

ROOT = Path(__file__).resolve().parents[2]
PUBLISHED_SCHEMA = ROOT / "contracts" / "subdivision-snapshot.v1.schema.json"
PUBLISHED_EXAMPLE = ROOT / "contracts" / "subdivision-snapshot.v1.example.json"


def test_packaged_and_published_schema_are_equivalent() -> None:
    packaged = json.loads(
        resources.files(SCHEMA_PACKAGE).joinpath(SCHEMA_RESOURCE).read_text("utf-8")
    )
    published = json.loads(PUBLISHED_SCHEMA.read_text("utf-8"))
    assert packaged == published
    assert load_snapshot_schema() == published


def test_schema_is_declared_as_package_data() -> None:
    pyproject: dict[str, Any] = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))
    package_data = pyproject["tool"]["setuptools"]["package-data"]
    assert SCHEMA_RESOURCE in package_data[SCHEMA_PACKAGE]
    assert "required-locales.v1.json" in package_data[SCHEMA_PACKAGE]
    assert "selection-profile.v1.json" in package_data[SCHEMA_PACKAGE]


def test_example_is_the_sealed_synthetic_v1_and_validates_against_the_schema() -> None:
    published = json.loads(PUBLISHED_EXAMPLE.read_text("utf-8"))
    assert published == fx.snapshot_v1()
    assert content_digest_matches(published)
    Draft202012Validator(load_snapshot_schema()).validate(published)


def test_reader_accepts_example_and_rejects_bad_json_shape(tmp_path: Path) -> None:
    assert read_snapshot_document(PUBLISHED_EXAMPLE) == json.loads(
        PUBLISHED_EXAMPLE.read_text("utf-8")
    )
    bad = tmp_path / "bad.json"
    bad.write_text('{"snapshot_version": 1}', encoding="utf-8")
    with pytest.raises(SnapshotFormatError) as error:
        read_snapshot_document(bad)
    assert error.value.errors


def test_policy_and_selection_profile_are_versioned_valid_files() -> None:
    policy = load_required_locales()
    profile = load_selection_profile()
    assert policy.version == 1 and {item.code for item in policy.locales} == {"en", "es"}
    assert profile.version == 1
    assert "province" in profile.included_categories
    assert "municipality" in profile.excluded_categories
    included_ar, excluded_ar = profile.for_country("AR")
    assert "province" in included_ar and "department" in excluded_ar
    assert "municipality" in profile.excluded_categories
