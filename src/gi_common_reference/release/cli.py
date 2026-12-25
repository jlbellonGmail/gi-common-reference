"""CLI de release: incorporar (o previsualizar) un release completo de PREP en un solo paso.

    python -m gi_common_reference.release.cli incorporate <carpeta catalogs/>
    python -m gi_common_reference.release.cli diff <carpeta catalogs/>

Verifica el sha256 de cada snapshot contra `index.json` antes de tocar la base y ejecuta, en el
orden de `docs/dependency-graph.json`, la CLI de cada catálogo (`incorporate` o `diff`) como
subproceso: las reglas y validaciones son las de esa CLI. Un catálogo opcional que el release no
declara se omite con aviso (hoy `timezones`). Se detiene en el primer `RECHAZADO`, es
idempotente (lo ya incorporado da `NO-OP`) y termina con `check-integrity` de Currencies y un
resumen por catálogo. Cada catálogo es atómico por separado: no hay una transacción conjunta.

La conexión se toma de `REFERENCE_DATABASE_URL` (rol `reference_loader`) y la heredan las CLIs.

Código de salida: 0 todo incorporado o no-op (o diff calculado) e íntegro; 1 rechazado o integridad
violada; 2 error operativo (variable ausente, índice o grafo inválidos, sha256 distinto, falla de
una CLI o de la base).

La salida nunca reproduce la cadena de conexión ni el texto de los errores del driver.
"""

import argparse
import io
import os
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from urllib.parse import urlsplit

from gi_common_reference.release.graph import GraphError, default_graph_path, load_graph
from gi_common_reference.release.manifest import ReleaseError, read_release
from gi_common_reference.release.orchestrator import (
    EXIT_ERROR,
    Console,
    Mode,
    Runner,
    RunOutput,
    run_release,
)

DATABASE_URL = "REFERENCE_DATABASE_URL"
URL_PLACEHOLDER = f"<{DATABASE_URL}>"


def _tolerate_unencodable_output() -> None:
    """Conserva la codificación de stdout/stderr, pero escapa lo que esta no pueda representar."""
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="backslashreplace")


def secrets_of(conninfo: str) -> dict[str, str]:
    """La URL completa y su contraseña, con el texto que las reemplaza si aparecieran."""
    found = {conninfo: URL_PLACEHOLDER}
    try:
        password = urlsplit(conninfo).password
    except ValueError:
        password = None
    if password and len(password) >= 4:
        found[password] = "***"
    return found


def subprocess_runner(environ: Mapping[str, str]) -> Runner:
    """Ejecuta `python -m <cli> …` con el mismo intérprete y el entorno dado (incluida la URL)."""
    env = {**environ, "PYTHONIOENCODING": "utf-8"}

    def run(module: str, args: Sequence[str]) -> RunOutput:
        try:
            done = subprocess.run(
                [sys.executable, "-m", module, *args], env=env, capture_output=True, check=False
            )
        except OSError as error:
            return RunOutput(
                EXIT_ERROR, "", f"error: no se pudo ejecutar la CLI: {type(error).__name__}"
            )
        return RunOutput(
            done.returncode,
            done.stdout.decode("utf-8", errors="replace"),
            done.stderr.decode("utf-8", errors="replace"),
        )

    return run


def main(
    argv: Sequence[str] | None = None,
    *,
    environ: Mapping[str, str] | None = None,
    runner: Runner | None = None,
) -> int:
    _tolerate_unencodable_output()
    parser = argparse.ArgumentParser(prog="release", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in (
        ("incorporate", "incorporar los catálogos del release en orden"),
        ("diff", "mostrar qué cambiaría cada catálogo, sin escribir"),
    ):
        command = commands.add_parser(name, help=text)
        command.add_argument("catalogs", type=Path, help="carpeta catalogs/ del release de PREP")
        command.add_argument(
            "--graph",
            type=Path,
            default=None,
            help="grafo de dependencias (por defecto docs/dependency-graph.json del repositorio)",
        )
    args = parser.parse_args(argv)
    mode: Mode = "diff" if args.command == "diff" else "incorporate"

    env = os.environ if environ is None else environ
    conninfo = env.get(DATABASE_URL)
    if not conninfo:
        print(f"error: falta la variable de entorno {DATABASE_URL}", file=sys.stderr)
        return EXIT_ERROR
    console = Console(sys.stdout, sys.stderr, secrets_of(conninfo))

    try:
        nodes = load_graph(args.graph or default_graph_path())
        release = read_release(args.catalogs, [node.name for node in nodes])
    except GraphError as error:
        console.warn(f"error: grafo de dependencias: {error}")
        return EXIT_ERROR
    except ReleaseError as error:
        console.warn("error: el release no es utilizable; no se tocó la base:")
        for problem in error.problems:
            console.warn(f"  - {problem}")
        return EXIT_ERROR

    total = sum(len(entries) for entries in release.entries.values())
    console.say(
        f"release {release.directory}: {total} snapshot(s) verificados (sha256 = index.json); "
        f"orden: {' → '.join(n.name for n in nodes if n.name in release.entries)}"
    )
    report = run_release(nodes, release, runner or subprocess_runner(env), console, mode)
    return report.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
