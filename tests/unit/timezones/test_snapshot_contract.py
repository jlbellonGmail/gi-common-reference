"""Contrato del snapshot Time Zones: digest, schema empaquetado/publicado y lector."""

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from gi_common_reference.timezones.domain.digest import (
    CanonicalizationError,
    canonical_json,
    content_digest,
    content_digest_matches,
)
from gi_common_reference.timezones.infrastructure.snapshot_reader import (
    SCHEMA_PACKAGE,
    SCHEMA_RESOURCE,
    SnapshotFormatError,
    load_snapshot_schema,
    read_snapshot_document,
)
from tests.fixtures.timezones import EXAMPLE, build_snapshot, seal

ROOT = Path(__file__).resolve().parents[3]
LOCALE_VECTORS = ROOT / "contracts" / "locale-snapshot.v1.vectors.json"
PUBLISHED_SCHEMA = ROOT / "contracts" / "time-zones-snapshot.v1.schema.json"
REQUIRED = [
    "snapshot_version",
    "content_digest",
    "locale_snapshot_version",
    "country_snapshot_version",
    "tzdb",
    "provenance",
    "timezones",
    "aliases",
    "country_timezones",
    "localizations",
]


def write(tmp_path: Path, document: Any) -> Path:
    path = tmp_path / "snapshot.json"
    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    return path


def test_digest_reproduces_the_published_locale_vectors() -> None:
    vectors = json.loads(LOCALE_VECTORS.read_text(encoding="utf-8"))
    for vector in vectors["content_digest"]:
        body = {k: v for k, v in vector["document"].items() if k != "content_digest"}
        assert canonical_json(body).decode("utf-8") == vector["canonical"], vector["name"]
        assert content_digest(vector["document"]) == vector["digest"], vector["name"]


def test_canonical_json_rejects_what_the_locale_vectors_reject() -> None:
    vectors = json.loads(LOCALE_VECTORS.read_text(encoding="utf-8"))
    for vector in vectors["errors"]:
        document = vector["document"] if "document" in vector else json.loads(vector["jsonText"])
        with pytest.raises(CanonicalizationError):
            content_digest(document)


def test_packaged_and_published_schemas_are_equivalent() -> None:
    from importlib import resources

    packaged = json.loads(
        resources.files(SCHEMA_PACKAGE).joinpath(SCHEMA_RESOURCE).read_text("utf-8")
    )
    published = json.loads(PUBLISHED_SCHEMA.read_text("utf-8"))
    assert packaged == published
    assert load_snapshot_schema() == published


def test_the_published_example_is_valid_sealed_and_matches_the_builder() -> None:
    document = read_snapshot_document(EXAMPLE)
    assert content_digest_matches(document)
    assert json.loads(EXAMPLE.read_text(encoding="utf-8")) == build_snapshot()
    assert document["provenance"]["unresolved_conflicts"] == []
    assert "sintético" in document["provenance"]["sources"][0]["name"]


def test_the_default_snapshot_is_read_unchanged(tmp_path: Path) -> None:
    document = build_snapshot()
    assert read_snapshot_document(write(tmp_path, document)) == document


def test_float_and_duplicate_keys_are_rejected(tmp_path: Path) -> None:
    path = tmp_path / "float.json"
    path.write_text('{"snapshot_version": 1.5}', encoding="utf-8")
    with pytest.raises(SnapshotFormatError):
        read_snapshot_document(path)
    path.write_text('{"snapshot_version": 1, "snapshot_version": 2}', encoding="utf-8")
    with pytest.raises(SnapshotFormatError):
        read_snapshot_document(path)


@pytest.mark.parametrize("field", REQUIRED)
def test_each_required_field_is_enforced(tmp_path: Path, field: str) -> None:
    document = build_snapshot()
    del document[field]
    with pytest.raises(SnapshotFormatError) as error:
        read_snapshot_document(write(tmp_path, document))
    assert any(field in problem for problem in error.value.errors)


def test_a_wrong_declared_digest_is_detected() -> None:
    document = build_snapshot()
    tampered = copy.deepcopy(document)
    tampered["timezones"][0]["status"] = "inactive"
    assert content_digest_matches(document)
    assert not content_digest_matches(tampered)
    assert content_digest_matches(seal(tampered))


def test_the_schema_only_accepts_the_supported_tzdb_profile(tmp_path: Path) -> None:
    document = build_snapshot()
    document["tzdb"]["profile"] = "tzdb-iana-v2"
    with pytest.raises(SnapshotFormatError) as error:
        read_snapshot_document(write(tmp_path, seal(document)))
    assert error.value.errors == ["/tzdb/profile: 'tzdb-iana-v1' was expected"]
