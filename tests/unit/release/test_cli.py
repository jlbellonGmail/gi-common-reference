"""T2: la CLI del release valida entorno, grafo e índice antes de ejecutar nada (RF-1, RF-3,
RF-14, CA-8, CA-9)."""

import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import pytest

from gi_common_reference.release import cli
from gi_common_reference.release.orchestrator import (
    DIFF_CATALOGS,
    INTEGRITY_CATALOG,
    INTEGRITY_COMMAND,
    RunOutput,
)
from tests.unit.release.helpers import ORDER, ROOT, write_release

URL = "postgresql://reference_loader:muy-secreta@db.example:5432/base"


class Recorder:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[str, ...]]] = []

    def __call__(self, module: str, args: Sequence[str]) -> RunOutput:
        self.calls.append((module, tuple(args)))
        if args[0] == "check-integrity":
            return RunOutput(0, "INTEGRO: ok\n", "")
        return RunOutput(0, ("DIFF x\n" if args[0] == "diff" else "INCORPORADO x\n"), "")


def test_without_the_database_url_nothing_runs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runner = Recorder()
    code = cli.main(["incorporate", str(write_release(tmp_path))], environ={}, runner=runner)
    assert code == 2 and runner.calls == []
    assert "falta la variable de entorno REFERENCE_DATABASE_URL" in capsys.readouterr().err


def test_a_corrupt_release_exits_2_before_any_cli(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    catalogs = write_release(tmp_path)
    (catalogs / "units" / "units-snapshot.v1.json").write_bytes(b"{}")
    runner = Recorder()
    code = cli.main(
        ["incorporate", str(catalogs)], environ={"REFERENCE_DATABASE_URL": URL}, runner=runner
    )
    captured = capsys.readouterr()
    assert code == 2 and runner.calls == []
    assert "el release no es utilizable; no se tocó la base" in captured.err
    assert "units v1: el sha256 de units-snapshot.v1.json no coincide" in captured.err
    assert "muy-secreta" not in captured.out + captured.err


def test_a_missing_graph_exits_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    runner = Recorder()
    code = cli.main(
        ["diff", str(write_release(tmp_path)), "--graph", str(tmp_path / "none.json")],
        environ={"REFERENCE_DATABASE_URL": URL},
        runner=runner,
    )
    assert code == 2 and runner.calls == []
    assert "grafo de dependencias" in capsys.readouterr().err


def test_without_graph_option_and_no_repository_graph_it_exits_2_and_asks_for_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Instalación no editable: el grafo no se empaqueta y hay que indicar `--graph`."""
    absent = tmp_path / "docs" / "dependency-graph.json"
    monkeypatch.setattr(cli, "default_graph_path", lambda: absent)
    runner = Recorder()
    code = cli.main(
        ["diff", str(write_release(tmp_path))],
        environ={"REFERENCE_DATABASE_URL": URL},
        runner=runner,
    )
    assert code == 2 and runner.calls == []
    assert (
        f"error: grafo de dependencias: no existe el grafo de dependencias {absent}: "
        "ejecutar desde una copia del repositorio o indicar --graph"
    ) in capsys.readouterr().err


@pytest.mark.parametrize("command", ["incorporate", "diff"])
def test_a_valid_release_runs_each_cli_and_never_prints_the_url(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], command: str
) -> None:
    runner = Recorder()
    code = cli.main(
        [command, str(write_release(tmp_path))],
        environ={"REFERENCE_DATABASE_URL": URL},
        runner=runner,
    )
    captured = capsys.readouterr()
    assert code == 0
    assert {args[0] for _, args in runner.calls} == {command, "check-integrity"}
    assert "7 snapshot(s) verificados" in captured.out
    assert (
        "locales → regions → countries → subdivisions → currencies → units → timezones"
        in captured.out
    )
    assert "muy-secreta" not in captured.out + captured.err and URL not in captured.out


def test_secrets_cover_the_url_and_its_password() -> None:
    assert cli.secrets_of(URL) == {URL: "<REFERENCE_DATABASE_URL>", "muy-secreta": "***"}
    assert cli.secrets_of("host=db user=x") == {"host=db user=x": "<REFERENCE_DATABASE_URL>"}
    assert "abc" not in cli.secrets_of("postgresql://u:abc@h/b")  # demasiado corta para reemplazar


def test_the_subprocess_runner_uses_this_interpreter_and_decodes_utf8() -> None:
    run = cli.subprocess_runner(
        {k: v for k, v in __import__("os").environ.items() if k != "REFERENCE_DATABASE_URL"}
    )
    output = run("gi_common_reference.locales.interfaces.cli", ["incorporate", "x.json"])
    assert output.exit_code == 2
    assert "falta la variable de entorno REFERENCE_DATABASE_URL" in output.stderr


def _offers(module: str, command: str) -> bool:
    done = subprocess.run(
        [sys.executable, "-m", module, command, "--help"],
        capture_output=True,
        cwd=ROOT,
        check=False,
    )
    assert done.returncode in (0, 2), done.stderr
    return done.returncode == 0


@pytest.mark.parametrize("catalog", ORDER)
def test_declared_capabilities_match_the_real_catalog_clis(catalog: str) -> None:
    """CA-9: `diff` y `check-integrity` se piden solo a las CLIs que los ofrecen."""
    module = f"gi_common_reference.{catalog}.interfaces.cli"
    assert _offers(module, "incorporate")
    assert _offers(module, "diff") is (catalog in DIFF_CATALOGS)
    assert _offers(module, INTEGRITY_COMMAND) is (catalog == INTEGRITY_CATALOG)
