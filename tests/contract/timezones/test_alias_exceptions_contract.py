"""CA-14: PREP declara sus excepciones de alias sin que el schema rechace el documento."""

import json
from pathlib import Path

from gi_common_reference.timezones.infrastructure.snapshot_reader import read_snapshot_document
from tests.fixtures.timezones import build_snapshot, provenance_default


def test_provenance_may_record_the_alias_exceptions(tmp_path: Path) -> None:
    provenance = provenance_default()
    provenance["alias_exceptions"] = {
        "retargeted": [{"alias": "A/B", "source_target": "C/D", "published_target": "E/F"}],
        "withheld": [{"alias": "G/H", "source_target": "C/D"}],
    }
    path = tmp_path / "snapshot.json"
    path.write_text(json.dumps(build_snapshot(provenance=provenance)), encoding="utf-8")

    assert (
        read_snapshot_document(path)["provenance"]["alias_exceptions"]
        == (provenance["alias_exceptions"])
    )
