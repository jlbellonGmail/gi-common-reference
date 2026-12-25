"""Secuencia de un release: CLI de cada catálogo en orden, parada, `diff`, integridad y resumen.

Cada paso ejecuta la CLI del catálogo mediante un `Runner` inyectado (en producción, un
subproceso `python -m <cli>`), así que las reglas, validaciones, transacción y mensajes son los de
`incorporate`/`diff` de ese catálogo (RF-5). Aquí solo se decide qué ejecutar, cuándo parar y qué
resumir. Cada catálogo es atómico por separado; no hay transacción conjunta (RF-8).

Un catálogo opcional que el release no declara (`Release.omitted`) no se ejecuta: se avisa y figura
`OMITIDO` en el resumen. Como el release no lo cambia, no vuelve `provisional` a ningún dependiente.

Resultado de un paso (D5 del plan): código de salida de la CLI + prefijo de la primera línea de su
stdout. Cualquier otra combinación es un error operativo, nunca un éxito supuesto.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Literal, TextIO

from gi_common_reference.release.graph import CatalogNode
from gi_common_reference.release.manifest import Release, SnapshotEntry

# Subcomandos que ofrece cada CLI (verificado contra sus parsers por `tests/unit/release`).
DIFF_CATALOGS = frozenset({"countries", "currencies", "units", "subdivisions", "timezones"})
INTEGRITY_CATALOG, INTEGRITY_COMMAND = "currencies", "check-integrity"

EXIT_OK, EXIT_REJECTED, EXIT_ERROR = 0, 1, 2
Mode = Literal["incorporate", "diff"]


@dataclass(frozen=True)
class RunOutput:
    exit_code: int
    stdout: str
    stderr: str


Runner = Callable[[str, Sequence[str]], RunOutput]  # (módulo de la CLI, argumentos)


class Status(StrEnum):
    INCORPORATED = "INCORPORADO"
    NOOP = "NO-OP"
    DIFF = "DIFF"
    NO_DIFF = "SIN DIFF"
    REJECTED = "RECHAZADO"
    ERROR = "ERROR"
    NOT_RUN = "NO EJECUTADO"
    OMITTED = "OMITIDO"


class Integrity(StrEnum):
    OK = "INTEGRO"
    VIOLATED = "INTEGRIDAD VIOLADA"
    ERROR = "ERROR"
    NOT_RUN = "NO EJECUTADO"


@dataclass(frozen=True)
class StepResult:
    catalog: str
    version: int
    status: Status
    provisional: bool = False


@dataclass
class ReleaseReport:
    mode: Mode
    steps: list[StepResult] = field(default_factory=list)
    integrity: Integrity = Integrity.NOT_RUN
    exit_code: int = EXIT_OK


EXPECTED: Mapping[Mode, tuple[tuple[str, Status], ...]] = {
    "incorporate": (("INCORPORADO", Status.INCORPORATED), ("NO-OP", Status.NOOP)),
    "diff": (("DIFF", Status.DIFF), ("NO-OP", Status.NOOP)),
}
FLAG_HINT = (
    "nota: las banderas de Countries son package-data: este comando no las copia. Copiar los SVG "
    "de {assets} a src/gi_common_reference/countries/assets/flags/, reinstalar el paquete y "
    "volver a ejecutar (docs/operacion.md, «Banderas»)."
)


@dataclass
class Console:
    """Salida del comando; reemplaza los secretos si una CLI llegara a imprimirlos (RF-14)."""

    out: TextIO
    err: TextIO
    secrets: Mapping[str, str] = field(default_factory=dict)  # secreto → reemplazo

    def clean(self, text: str) -> str:
        for secret, placeholder in sorted(self.secrets.items(), key=lambda s: -len(s[0])):
            if secret:
                text = text.replace(secret, placeholder)
        return text

    def say(self, text: str = "") -> None:
        print(self.clean(text), file=self.out)

    def warn(self, text: str) -> None:
        print(self.clean(text), file=self.err)

    def relay(self, label: str, output: RunOutput) -> None:
        for line in output.stdout.splitlines():
            self.say(f"[{label}] {line}")
        for line in output.stderr.splitlines():
            self.warn(f"[{label}] {line}")


def _first_line(text: str) -> str:
    return next((line.strip() for line in text.splitlines() if line.strip()), "")


def classify(output: RunOutput, mode: Mode) -> Status:
    if output.exit_code == EXIT_OK:
        first = _first_line(output.stdout)
        for prefix, status in EXPECTED[mode]:
            if first.startswith(prefix):
                return status
        return Status.ERROR
    if output.exit_code == EXIT_REJECTED and "RECHAZADO" in output.stderr:
        return Status.REJECTED
    return Status.ERROR


def _missing_flags(output: RunOutput) -> bool:
    return "RF-49" in output.stderr and "el asset no existe" in output.stderr


def _check_integrity(nodes: Sequence[CatalogNode], runner: Runner, console: Console) -> Integrity:
    node = next((n for n in nodes if n.name == INTEGRITY_CATALOG), None)
    if node is None:
        console.warn(f"aviso: el grafo no declara {INTEGRITY_CATALOG}: no se verifica integridad")
        return Integrity.NOT_RUN
    label = f"{INTEGRITY_CATALOG} {INTEGRITY_COMMAND}"
    console.say(f"[{label}] python -m {node.cli} {INTEGRITY_COMMAND}")
    output = runner(node.cli, [INTEGRITY_COMMAND])
    console.relay(label, output)
    first = _first_line(output.stdout)
    if output.exit_code == EXIT_OK and first.startswith(Integrity.OK.value):
        return Integrity.OK
    if output.exit_code == EXIT_REJECTED and Integrity.VIOLATED.value in output.stderr:
        return Integrity.VIOLATED
    console.warn(f"error: salida no reconocida de {INTEGRITY_COMMAND} (código {output.exit_code})")
    return Integrity.ERROR


def run_release(
    nodes: Sequence[CatalogNode],
    release: Release,
    runner: Runner,
    console: Console,
    mode: Mode = "incorporate",
) -> ReleaseReport:
    """Ejecuta el release en el orden de `nodes` y devuelve el informe con el código de salida."""
    report = ReleaseReport(mode)
    plan: list[tuple[CatalogNode, SnapshotEntry]] = [
        (node, entry) for node in nodes for entry in release.entries.get(node.name, ())
    ]
    for name in release.omitted:
        console.warn(
            f"aviso: el release no declara {name} (catálogo opcional): se omite; no se ejecuta su "
            "CLI y la base conserva lo que ya tenga de ese catálogo."
        )
    settled: dict[str, bool] = {node.name: True for node in nodes}  # todo NO-OP hasta ahora
    stopped = False
    for node, entry in plan:
        label = f"{node.name} v{entry.version}"
        if stopped:
            report.steps.append(StepResult(node.name, entry.version, Status.NOT_RUN))
            continue
        provisional = mode == "diff" and not (
            settled[node.name] and all(settled[d] for d in node.depends_on)
        )
        if mode == "diff" and node.name not in DIFF_CATALOGS:
            console.say(
                f"[{label}] SIN DIFF: el catálogo no ofrece `diff`; se valida al incorporar"
            )
            report.steps.append(StepResult(node.name, entry.version, Status.NO_DIFF))
            settled[node.name] = False
            continue

        console.say(f"[{label}] python -m {node.cli} {mode} {entry.path}")
        output = runner(node.cli, [mode, str(entry.path)])
        console.relay(label, output)
        status = classify(output, mode)
        if status is Status.ERROR and output.exit_code in (EXIT_OK, EXIT_REJECTED):
            console.warn(f"[{label}] error: salida no reconocida de la CLI ({output.exit_code})")
        if status is not Status.NOOP:
            settled[node.name] = False
        keep_provisional = provisional and status in (Status.DIFF, Status.REJECTED)
        report.steps.append(StepResult(node.name, entry.version, status, keep_provisional))

        if status is Status.REJECTED:
            if _missing_flags(output):
                console.warn(FLAG_HINT.format(assets=entry.assets or "la carpeta de assets"))
            if mode == "incorporate":
                console.warn(
                    f"RECHAZADO en {label}: el release se detiene. Los catálogos anteriores "
                    "quedan incorporados (cada uno es atómico); corregir y volver a ejecutar."
                )
                report.exit_code, stopped = EXIT_REJECTED, True
            elif not keep_provisional:
                report.exit_code = max(report.exit_code, EXIT_REJECTED)
        elif status is Status.ERROR:
            console.warn(f"ERROR en {label}: el release se detiene (código {output.exit_code}).")
            report.exit_code, stopped = EXIT_ERROR, True

    if not stopped:
        report.integrity = _check_integrity(nodes, runner, console)
        if report.integrity is Integrity.VIOLATED:
            report.exit_code = max(report.exit_code, EXIT_REJECTED)
        elif report.integrity is Integrity.ERROR:
            report.exit_code = EXIT_ERROR
    _summary(nodes, release.omitted, report, console)
    return report


def _summary(
    nodes: Sequence[CatalogNode], omitted: Sequence[str], report: ReleaseReport, console: Console
) -> None:
    width = max([len(node.name) for node in nodes] + [len("integridad")])
    console.say()
    console.say(f"RESUMEN ({report.mode})")
    for node in nodes:
        steps = [step for step in report.steps if step.catalog == node.name]
        text = "; ".join(
            f"v{s.version} {s.status.value}{' (provisional)' if s.provisional else ''}"
            for s in steps
        )
        if node.name in omitted:
            text = f"{Status.OMITTED.value} (opcional; el release no lo declara)"
        console.say(f"  {node.name:<{width}}  {text}")
    console.say(f"  {'integridad':<{width}}  {report.integrity.value}")
    if any(step.provisional for step in report.steps):
        console.say(
            "  (provisional: depende de un catálogo que este release todavía no incorporó; "
            "`diff` evalúa contra la base actual y la verificación definitiva es incorporar)"
        )
    verdict = {EXIT_OK: "OK", EXIT_REJECTED: "RECHAZADO", EXIT_ERROR: "ERROR"}[report.exit_code]
    rejected = any(step.status is Status.REJECTED and not step.provisional for step in report.steps)
    if report.exit_code == EXIT_REJECTED and not rejected:
        verdict = Integrity.VIOLATED.value
    console.say(f"RESULTADO: {verdict} (código {report.exit_code})")
