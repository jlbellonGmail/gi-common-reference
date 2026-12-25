"""010 RF-24: un release puede omitir `timezones`, y solo eso, hasta que PREP lo publique.

Contra el grafo real del repositorio, a través de la CLI del release y con un runner falso.
"""

import json
from collections.abc import Sequence
from pathlib import Path

import pytest

from gi_common_reference.release import cli
from gi_common_reference.release.graph import load_graph
from gi_common_reference.release.manifest import OPTIONAL_CATALOGS, read_release
from gi_common_reference.release.orchestrator import RunOutput
from tests.unit.release.helpers import GRAPH_PATH, ORDER, write_release

ENVIRON = {"REFERENCE_DATABASE_URL": "postgresql://reference_loader@db.example:5432/base"}
MANDATORY = ("locales", "regions", "countries", "subdivisions", "currencies", "units")


class Recorder:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def __call__(self, module: str, args: Sequence[str]) -> RunOutput:
        self.calls.append((module.split(".")[1], args[0]))
        if args[0] == "check-integrity":
            return RunOutput(0, "INTEGRO: ok\n", "")
        return RunOutput(0, "DIFF x\n" if args[0] == "diff" else "INCORPORADO x\n", "")


def release_of(directory: Path, names: Sequence[str]) -> Path:
    return write_release(directory, {name: (1,) for name in names})


def run(command: str, catalogs: Path, capsys: pytest.CaptureFixture[str]) -> tuple[int, str, str]:
    code = cli.main([command, str(catalogs)], environ=ENVIRON, runner=Recorder())
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_only_timezones_is_optional_and_nothing_mandatory_depends_on_it() -> None:
    nodes = load_graph(GRAPH_PATH)
    assert OPTIONAL_CATALOGS == {"timezones"}
    assert tuple(n.name for n in nodes if n.name not in OPTIONAL_CATALOGS) == MANDATORY
    for node in nodes:
        if node.name not in OPTIONAL_CATALOGS:
            assert not set(node.depends_on) & OPTIONAL_CATALOGS, node.name


@pytest.mark.parametrize("command", ["incorporate", "diff"])
def test_a_release_without_timezones_runs_the_rest_and_says_it_is_omitted(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], command: str
) -> None:
    runner = Recorder()
    code = cli.main([command, str(release_of(tmp_path, MANDATORY))], environ=ENVIRON, runner=runner)
    out, err = capsys.readouterr()
    assert code == 0, out + err
    ran = [catalog for catalog, verb in runner.calls if verb == command]
    expected = (
        list(MANDATORY)
        if command == "incorporate"
        else [c for c in MANDATORY if c not in ("locales", "regions")]
    )
    assert ran == expected
    assert runner.calls[-1] == ("currencies", "check-integrity")
    assert "aviso: el release no declara timezones (catálogo opcional): se omite" in err
    assert "6 snapshot(s) verificados" in out
    assert "locales → regions → countries → subdivisions → currencies → units\n" in out
    assert "timezones     OMITIDO (opcional; el release no lo declara)" in out
    assert "RESULTADO: OK (código 0)" in out


@pytest.mark.parametrize("command", ["incorporate", "diff"])
def test_a_release_with_timezones_runs_it_like_the_others(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], command: str
) -> None:
    runner = Recorder()
    code = cli.main([command, str(release_of(tmp_path, ORDER))], environ=ENVIRON, runner=runner)
    out, err = capsys.readouterr()
    assert code == 0
    assert ("timezones", command) in runner.calls
    assert "OMITIDO" not in out and "aviso:" not in err


def test_a_declared_timezones_is_verified_like_the_others(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    catalogs = release_of(tmp_path, ORDER)
    (catalogs / "timezones" / "timezones-snapshot.v1.json").write_bytes(b"{}")
    code, out, err = run("incorporate", catalogs, capsys)
    assert code == 2 and "[locales v1]" not in out
    assert "timezones v1: el sha256 de timezones-snapshot.v1.json no coincide" in err


@pytest.mark.parametrize("declared", [[], None])
def test_a_declared_but_empty_timezones_is_not_an_omission(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], declared: object
) -> None:
    catalogs = release_of(tmp_path, MANDATORY)
    index = json.loads((catalogs / "index.json").read_text("utf-8"))
    index["catalogs"]["timezones"] = declared
    (catalogs / "index.json").write_text(json.dumps(index), encoding="utf-8")
    code, _, err = run("incorporate", catalogs, capsys)
    assert code == 2
    assert "timezones: el índice no declara ninguna versión" in err


@pytest.mark.parametrize("command", ["incorporate", "diff"])
@pytest.mark.parametrize("missing", MANDATORY)
def test_every_other_catalog_is_still_mandatory(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], command: str, missing: str
) -> None:
    catalogs = release_of(tmp_path, [c for c in MANDATORY if c != missing])
    code, out, err = run(command, catalogs, capsys)
    assert code == 2 and out == ""
    assert f"el índice no declara el catálogo {missing} (un release es completo)" in err
    assert "no declara el catálogo timezones" not in err


@pytest.mark.parametrize("command", ["incorporate", "diff"])
def test_an_unknown_catalog_is_still_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], command: str
) -> None:
    catalogs = release_of(tmp_path, (*MANDATORY, "languages"))
    code, out, err = run(command, catalogs, capsys)
    assert code == 2 and out == ""
    assert "el índice declara languages, que no está en el grafo de dependencias" in err


def test_the_omitted_catalogs_are_reported_by_the_manifest(tmp_path: Path) -> None:
    assert read_release(release_of(tmp_path, MANDATORY), ORDER).omitted == ("timezones",)
    assert read_release(release_of(tmp_path / "full", ORDER), ORDER).omitted == ()
