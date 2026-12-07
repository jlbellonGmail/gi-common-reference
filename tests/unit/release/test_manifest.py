"""T1: índice del release y sha256 de cada snapshot (RF-2, RF-3, CA-4)."""

import json
from pathlib import Path
from typing import Any

import pytest

from gi_common_reference.release.manifest import ReleaseError, read_release
from tests.unit.release.helpers import ORDER, write_release


def index_of(catalogs: Path) -> dict[str, Any]:
    document: dict[str, Any] = json.loads((catalogs / "index.json").read_text("utf-8"))
    return document


def rewrite(catalogs: Path, document: dict[str, Any]) -> None:
    (catalogs / "index.json").write_text(json.dumps(document), encoding="utf-8")


def problems(catalogs: Path) -> list[str]:
    with pytest.raises(ReleaseError) as caught:
        read_release(catalogs, ORDER)
    return caught.value.problems


def test_a_valid_release_resolves_each_file_inside_the_given_folder(tmp_path: Path) -> None:
    catalogs = write_release(tmp_path)
    release = read_release(catalogs, ORDER)
    assert set(release.entries) == set(ORDER)
    entry = release.entries["countries"][0]
    assert entry.path == catalogs / "countries" / "countries-snapshot.v1.json"
    assert entry.assets == "catalogs/countries/country-snapshot.v1.flags"


def test_the_folder_may_be_renamed_because_paths_resolve_against_it(tmp_path: Path) -> None:
    catalogs = write_release(tmp_path)
    renamed = catalogs.rename(tmp_path / "release-1.0.0")
    assert read_release(renamed, ORDER).entries["locales"][0].path.parent.parent == renamed


def test_versions_of_a_catalog_are_returned_in_ascending_order(tmp_path: Path) -> None:
    catalogs = write_release(tmp_path, {**{n: (1,) for n in ORDER}, "locales": (2, 1)})
    assert [e.version for e in read_release(catalogs, ORDER).entries["locales"]] == [1, 2]


def test_a_modified_snapshot_is_reported_with_both_digests(tmp_path: Path) -> None:
    catalogs = write_release(tmp_path)
    (catalogs / "regions" / "regions-snapshot.v1.json").write_bytes(b'{"altered": true}')
    found = problems(catalogs)
    assert len(found) == 1
    assert found[0].startswith("regions v1: el sha256 de regions-snapshot.v1.json no coincide")
    assert "índice sha256:" in found[0] and "archivo sha256:" in found[0]


def test_every_problem_is_reported_not_only_the_first(tmp_path: Path) -> None:
    catalogs = write_release(tmp_path)
    (catalogs / "regions" / "regions-snapshot.v1.json").write_bytes(b"x")
    (catalogs / "units" / "units-snapshot.v1.json").unlink()
    found = problems(catalogs)
    assert any(p.startswith("regions v1: el sha256") for p in found)
    assert any(p.startswith("units v1: no existe") for p in found)


@pytest.mark.parametrize(
    "path",
    [
        "../outside.json",
        "catalogs/../outside.json",
        "/etc/passwd",
        "C:/x/catalogs/a.json",
        "other/locales.json",
        "catalogs",
        "catalogs\\locales\\a.json",
        "",
        None,
    ],
)
def test_unsafe_or_foreign_paths_are_refused(tmp_path: Path, path: object) -> None:
    catalogs = write_release(tmp_path)
    document = index_of(catalogs)
    document["catalogs"]["locales"][0]["file"] = path
    rewrite(catalogs, document)
    assert problems(catalogs) == [
        "locales v1: `file` debe ser una ruta relativa segura bajo catalogs/"
    ]


@pytest.mark.parametrize("digest", ["abc", "sha256:XYZ", "sha1:" + "0" * 40, None])
def test_a_malformed_sha256_is_refused(tmp_path: Path, digest: object) -> None:
    catalogs = write_release(tmp_path)
    document = index_of(catalogs)
    document["catalogs"]["units"][0]["sha256"] = digest
    rewrite(catalogs, document)
    assert problems(catalogs) == ["units v1: `sha256` debe tener la forma sha256:<64 hex>"]


def test_the_index_must_declare_exactly_the_graph_catalogs(tmp_path: Path) -> None:
    catalogs = write_release(tmp_path, {n: (1,) for n in ORDER if n != "units"})
    document = index_of(catalogs)
    document["catalogs"]["languages"] = []
    rewrite(catalogs, document)
    found = problems(catalogs)
    assert "el índice no declara el catálogo units (un release es completo)" in found
    assert "el índice declara languages, que no está en el grafo de dependencias" in found


@pytest.mark.parametrize("versions", [[], "1", [{"version": 0}], [{"version": True}], ["x"]])
def test_invalid_version_lists_are_refused(tmp_path: Path, versions: object) -> None:
    catalogs = write_release(tmp_path)
    document = index_of(catalogs)
    document["catalogs"]["currencies"] = versions
    rewrite(catalogs, document)
    found = problems(catalogs)
    assert len(found) == 1 and found[0].startswith("currencies")


def test_a_repeated_version_is_refused(tmp_path: Path) -> None:
    catalogs = write_release(tmp_path)
    document = index_of(catalogs)
    document["catalogs"]["units"].append(dict(document["catalogs"]["units"][0]))
    rewrite(catalogs, document)
    assert problems(catalogs) == ["units: el índice repite una versión"]


def test_a_missing_or_invalid_index_is_an_error(tmp_path: Path) -> None:
    assert problems(tmp_path)[0].startswith("no existe")
    (tmp_path / "index.json").write_text("{", encoding="utf-8")
    assert "no es JSON válido" in problems(tmp_path)[0]
    (tmp_path / "index.json").write_text("[]", encoding="utf-8")
    assert "falta el objeto `catalogs`" in problems(tmp_path)[0]


def test_the_real_prep_index_shape_is_accepted(tmp_path: Path) -> None:
    """Forma de `catalogs/index.json` de PREP v1.0.0 (claves extra como `content_digest`)."""
    catalogs = write_release(tmp_path, extra={"description": "Snapshots preparados por PREP."})
    document = index_of(catalogs)
    for entries in document["catalogs"].values():
        for entry in entries:
            entry |= {"content_digest": "sha256:" + "0" * 64, "rebuild": "exact"}
    rewrite(catalogs, document)
    assert read_release(catalogs, ORDER).entries["units"][0].version == 1
