"""T2: secuencia, parada, `diff`, integridad y resumen con un runner falso (RF-5–RF-13)."""

import io
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from gi_common_reference.release.graph import load_graph
from gi_common_reference.release.manifest import read_release
from gi_common_reference.release.orchestrator import (
    Console,
    Integrity,
    Mode,
    ReleaseReport,
    RunOutput,
    Status,
    classify,
    run_release,
)
from tests.unit.release.helpers import GRAPH_PATH, ORDER, write_release

OK_LINES = {
    "incorporate": "INCORPORADO snapshot_version={v} (…)",
    "diff": "DIFF snapshot_version={v}: 2 cambio(s)",
}
NOOP = "NO-OP snapshot_version={v} ya incorporado"
INTEGRO = RunOutput(0, "INTEGRO: ninguna asociación active abierta\n", "")


@dataclass
class FakeRunner:
    """Responde por catálogo (nombre en el módulo de la CLI) y registra cada llamada."""

    answers: dict[str, RunOutput] = field(default_factory=dict)
    integrity: RunOutput = INTEGRO
    calls: list[tuple[str, tuple[str, ...]]] = field(default_factory=list)

    def __call__(self, module: str, args: Sequence[str]) -> RunOutput:
        self.calls.append((module, tuple(args)))
        if args[0] == "check-integrity":
            return self.integrity
        catalog = module.split(".")[1]
        version = Path(args[1]).stem.rsplit(".v", 1)[1]
        default = RunOutput(0, OK_LINES[args[0]].format(v=version) + "\n", "")
        return self.answers.get(f"{catalog} v{version}", self.answers.get(catalog, default))

    def catalogs(self) -> list[str]:
        return [module.split(".")[1] for module, args in self.calls if args[0] != "check-integrity"]


def run(
    tmp_path: Path,
    runner: FakeRunner,
    mode: Mode = "incorporate",
    versions: dict[str, tuple[int, ...]] | None = None,
) -> tuple[ReleaseReport, str, str]:
    nodes = load_graph(GRAPH_PATH)
    release = read_release(write_release(tmp_path, versions), [n.name for n in nodes])
    out, err = io.StringIO(), io.StringIO()
    report = run_release(nodes, release, runner, Console(out, err), mode)
    return report, out.getvalue(), err.getvalue()


def statuses(report: ReleaseReport) -> list[tuple[str, int, Status, bool]]:
    return [(s.catalog, s.version, s.status, s.provisional) for s in report.steps]


def rejected(rule: str = "RF-19", message: str = "asociación inválida") -> RunOutput:
    return RunOutput(1, "", f"RECHAZADO snapshot_version=1\n  - {rule}: {message}\n")


def test_every_catalog_is_incorporated_in_the_graph_order_then_integrity(tmp_path: Path) -> None:
    runner = FakeRunner()
    report, out, _ = run(tmp_path, runner)
    assert runner.catalogs() == list(ORDER)
    assert runner.calls[0][0] == "gi_common_reference.locales.interfaces.cli"
    assert runner.calls[0][1][0] == "incorporate"
    assert runner.calls[-1] == (
        "gi_common_reference.currencies.interfaces.cli",
        ("check-integrity",),
    )
    assert report.exit_code == 0 and report.integrity is Integrity.OK
    assert [s.status for s in report.steps] == [Status.INCORPORATED] * len(ORDER)
    assert "[countries v1] INCORPORADO snapshot_version=1" in out
    summary = out.split("RESUMEN (incorporate)")[1].splitlines()
    assert summary[1].split() == ["locales", "v1", "INCORPORADO"]
    assert summary[len(ORDER) + 1].split() == ["integridad", "INTEGRO"]
    assert out.rstrip().endswith("RESULTADO: OK (código 0)")


def test_noop_catalogs_continue_so_a_rerun_resumes(tmp_path: Path) -> None:
    noop = {c: RunOutput(0, NOOP.format(v=1) + "\n", "") for c in ("locales", "regions")}
    report, _, _ = run(tmp_path, FakeRunner(noop))
    assert [s.status for s in report.steps] == [Status.NOOP] * 2 + [Status.INCORPORATED] * (
        len(ORDER) - 2
    )
    assert report.exit_code == 0


def test_versions_of_one_catalog_run_in_ascending_order(tmp_path: Path) -> None:
    runner = FakeRunner()
    versions = {**{n: (1,) for n in ORDER}, "locales": (2, 1)}
    report, out, _ = run(tmp_path, runner, versions=versions)
    assert [Path(a[1]).name for _, a in runner.calls[:2]] == [
        "locales-snapshot.v1.json",
        "locales-snapshot.v2.json",
    ]
    assert "v1 INCORPORADO; v2 INCORPORADO" in out


def test_the_first_rejection_stops_the_release_with_exit_1(tmp_path: Path) -> None:
    runner = FakeRunner({"countries": rejected("RF-48", "Region inactive")})
    report, out, err = run(tmp_path, runner)
    assert runner.catalogs() == ["locales", "regions", "countries"]  # ni integridad
    assert report.exit_code == 1 and report.integrity is Integrity.NOT_RUN
    assert statuses(report)[2:] == [
        ("countries", 1, Status.REJECTED, False),
        ("subdivisions", 1, Status.NOT_RUN, False),
        ("currencies", 1, Status.NOT_RUN, False),
        ("units", 1, Status.NOT_RUN, False),
        ("timezones", 1, Status.NOT_RUN, False),
    ]
    assert "[countries v1]   - RF-48: Region inactive" in err
    assert "RECHAZADO en countries v1: el release se detiene" in err
    assert "quedan incorporados" in err
    assert "currencies    v1 NO EJECUTADO" in out
    assert "RESULTADO: RECHAZADO (código 1)" in out


def test_an_operational_error_stops_with_exit_2(tmp_path: Path) -> None:
    runner = FakeRunner({"regions": RunOutput(2, "", "error: falló la base de datos: X\n")})
    report, out, err = run(tmp_path, runner)
    assert runner.catalogs() == ["locales", "regions"]
    assert report.exit_code == 2
    assert "ERROR en regions v1" in err and "RESULTADO: ERROR (código 2)" in out


@pytest.mark.parametrize(
    "output",
    [
        RunOutput(0, "algo inesperado\n", ""),
        RunOutput(0, "", ""),
        RunOutput(1, "", "sin la palabra esperada\n"),
        RunOutput(3, "INCORPORADO\n", ""),
        RunOutput(-9, "", ""),
    ],
)
def test_an_unrecognized_cli_result_is_an_error_never_a_success(
    tmp_path: Path, output: RunOutput
) -> None:
    report, _, _ = run(tmp_path, FakeRunner({"locales": output}))
    assert report.exit_code == 2 and report.steps[0].status is Status.ERROR


def test_a_diff_line_is_not_accepted_as_an_incorporation() -> None:
    assert classify(RunOutput(0, "DIFF snapshot_version=1\n", ""), "incorporate") is Status.ERROR
    assert classify(RunOutput(0, "INCORPORADO x\n", ""), "diff") is Status.ERROR


def test_violated_integrity_after_incorporating_exits_1(tmp_path: Path) -> None:
    violated = RunOutput(1, "", "INTEGRIDAD VIOLADA: 1 asociación(es) (RF-19)\n  - …\n")
    report, out, err = run(tmp_path, FakeRunner(integrity=violated))
    assert report.exit_code == 1 and report.integrity is Integrity.VIOLATED
    assert "[currencies check-integrity] INTEGRIDAD VIOLADA" in err
    assert "RESULTADO: INTEGRIDAD VIOLADA (código 1)" in out


def test_an_unrecognized_integrity_result_is_an_error(tmp_path: Path) -> None:
    report, _, _ = run(tmp_path, FakeRunner(integrity=RunOutput(2, "", "error: X\n")))
    assert report.exit_code == 2 and report.integrity is Integrity.ERROR


def test_missing_flags_add_the_package_data_note(tmp_path: Path) -> None:
    missing = rejected("RF-49", "bandera del país x (ar.svg): el asset no existe en el repositorio")
    report, _, err = run(tmp_path, FakeRunner({"countries": missing}))
    assert report.exit_code == 1
    assert "las banderas de Countries son package-data: este comando no las copia" in err
    assert "catalogs/countries/country-snapshot.v1.flags" in err
    assert "src/gi_common_reference/countries/assets/flags/" in err


def test_other_rejections_do_not_mention_flags(tmp_path: Path) -> None:
    _, _, err = run(tmp_path, FakeRunner({"countries": rejected("RF-49", "suma distinta")}))
    assert "package-data" not in err


# --- diff ------------------------------------------------------------------------------------


def test_diff_declares_catalogs_without_diff_and_marks_dependents_provisional(
    tmp_path: Path,
) -> None:
    runner = FakeRunner()
    report, out, _ = run(tmp_path, runner, "diff")
    assert runner.catalogs() == ["countries", "subdivisions", "currencies", "units", "timezones"]
    assert all(args[0] in ("diff", "check-integrity") for _, args in runner.calls)
    assert statuses(report) == [
        ("locales", 1, Status.NO_DIFF, False),
        ("regions", 1, Status.NO_DIFF, False),
        ("countries", 1, Status.DIFF, True),
        ("subdivisions", 1, Status.DIFF, True),
        ("currencies", 1, Status.DIFF, True),
        ("units", 1, Status.DIFF, True),
        ("timezones", 1, Status.DIFF, True),
    ]
    assert "[locales v1] SIN DIFF: el catálogo no ofrece `diff`" in out
    assert "countries     v1 DIFF (provisional)" in out
    assert "(provisional: depende de un catálogo que este release todavía no incorporó" in out
    assert report.exit_code == 0


def test_diff_does_not_stop_and_provisional_rejections_keep_exit_0(tmp_path: Path) -> None:
    runner = FakeRunner({"countries": rejected("RF-n", "Locale no tiene ningún snapshot")})
    report, _, _ = run(tmp_path, runner, "diff")
    assert runner.catalogs() == ["countries", "subdivisions", "currencies", "units", "timezones"]
    assert report.steps[2].status is Status.REJECTED and report.steps[2].provisional
    assert report.exit_code == 0 and report.integrity is Integrity.OK


def test_noop_is_never_provisional(tmp_path: Path) -> None:
    noop = RunOutput(0, NOOP.format(v=1) + ": sin cambios\n", "")
    report, out, _ = run(tmp_path, FakeRunner({"units": noop}), "diff")
    assert report.steps[5] == report.steps[5].__class__("units", 1, Status.NOOP, False)
    assert "units         v1 NO-OP" in out


def test_without_diff_in_locales_every_dependent_is_provisional(tmp_path: Path) -> None:
    """Countries NO-OP no es provisional; lo que depende de Locales (sin diff) sí."""
    noop = RunOutput(0, NOOP.format(v=1) + "\n", "")
    runner = FakeRunner({"countries": noop, "currencies": rejected(), "units": rejected()})
    report, _, _ = run(tmp_path, runner, "diff")
    # Locales/Regions no ofrecen diff: todo lo que depende de ellos es provisional.
    assert [s.provisional for s in report.steps[2:]] == [False, True, True, True, True]
    assert report.exit_code == 0


def test_a_later_version_of_the_same_catalog_is_provisional(tmp_path: Path) -> None:
    versions = {**{n: (1,) for n in ORDER}, "units": (1, 2)}
    noop_units = {"units v1": RunOutput(0, NOOP.format(v=1) + "\n", "")}
    runner = FakeRunner({"countries": rejected(), **noop_units})
    report, _, _ = run(tmp_path, runner, "diff", versions)
    assert statuses(report)[-3:] == [
        ("units", 1, Status.NOOP, False),
        ("units", 2, Status.DIFF, True),  # Locales sin diff
        ("timezones", 1, Status.DIFF, True),
    ]


def test_diff_with_settled_dependencies_is_definitive(tmp_path: Path) -> None:
    """Grafo donde Units no depende de nada: su rechazo en `diff` es definitivo (exit 1)."""
    import json

    from gi_common_reference.release.graph import parse_graph

    document = json.loads(GRAPH_PATH.read_text("utf-8"))
    document["modules"]["units"]["dependsOn"] = []
    nodes = parse_graph(document)
    release = read_release(write_release(tmp_path), [n.name for n in nodes])
    out, err = io.StringIO(), io.StringIO()
    report = run_release(
        nodes, release, FakeRunner({"units": rejected()}), Console(out, err), "diff"
    )
    units_step = next(s for s in report.steps if s.catalog == "units")
    assert units_step.status is Status.REJECTED and not units_step.provisional
    assert report.exit_code == 1 and "RESULTADO: RECHAZADO (código 1)" in out.getvalue()


def test_diff_stops_on_an_operational_error(tmp_path: Path) -> None:
    runner = FakeRunner({"countries": RunOutput(2, "", "error: X\n")})
    report, _, _ = run(tmp_path, runner, "diff")
    assert runner.catalogs() == ["countries"] and report.exit_code == 2


# --- secretos ----------------------------------------------------------------------------------


def test_secrets_in_relayed_output_are_replaced(tmp_path: Path) -> None:
    url = "postgresql://reference_loader:s3cr3t-pass@db:5432/base"
    leak = RunOutput(0, f"INCORPORADO {url}\n", f"aviso s3cr3t-pass {url}\n")
    nodes = load_graph(GRAPH_PATH)
    release = read_release(write_release(tmp_path), [n.name for n in nodes])
    out, err = io.StringIO(), io.StringIO()
    secrets = {url: "<REFERENCE_DATABASE_URL>", "s3cr3t-pass": "***"}
    run_release(nodes, release, FakeRunner({"locales": leak}), Console(out, err, secrets))
    assert "s3cr3t" not in out.getvalue() + err.getvalue()
    assert "INCORPORADO <REFERENCE_DATABASE_URL>" in out.getvalue()
    assert "aviso *** <REFERENCE_DATABASE_URL>" in err.getvalue()
