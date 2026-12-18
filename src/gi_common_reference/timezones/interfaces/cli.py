"""CLI de Time Zones: `incorporate <archivo>` y `diff <archivo>`.

Se ejecuta con `python -m gi_common_reference.timezones.interfaces.cli incorporate <archivo>`.
La conexión se toma de `REFERENCE_DATABASE_URL` (rol `reference_loader` para incorporar).
Código de salida: 0 incorporado, no-op o diff calculado; 1 snapshot inválido o rechazado;
2 error operativo. La salida nunca reproduce la cadena de conexión ni el texto del driver.
"""

import argparse
import io
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from gi_common_reference.timezones.application.diff import preview_snapshot
from gi_common_reference.timezones.application.incorporate import Outcome, incorporate_snapshot
from gi_common_reference.timezones.domain.errors import (
    InvalidConnectionString,
    PersistenceError,
    SchemaLoadError,
)
from gi_common_reference.timezones.domain.ports import (
    SnapshotFormatError,
    SnapshotReader,
    TimeZoneRepository,
)

DATABASE_URL = "REFERENCE_DATABASE_URL"

RepositoryFactory = Callable[[str], TimeZoneRepository]


def _tolerate_unencodable_output() -> None:
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="backslashreplace")


def main(
    argv: Sequence[str] | None = None,
    *,
    environ: Mapping[str, str] | None = None,
    repository_factory: RepositoryFactory,
    snapshot_reader: SnapshotReader,
) -> int:
    _tolerate_unencodable_output()
    parser = argparse.ArgumentParser(prog="timezones", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (
        ("incorporate", "incorporar un snapshot"),
        ("diff", "mostrar qué cambiaría un snapshot, sin escribir"),
    ):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("archivo", type=Path, help="snapshot JSON producido por PREP")
    args = parser.parse_args(argv)

    env = os.environ if environ is None else environ
    conninfo = env.get(DATABASE_URL)
    if not conninfo:
        print(f"error: falta la variable de entorno {DATABASE_URL}", file=sys.stderr)
        return 2

    try:
        document = snapshot_reader(args.archivo)
    except SnapshotFormatError as error:
        print("RECHAZADO: snapshot inválido", file=sys.stderr)
        for problem in error.errors:
            print(f"  - {problem}", file=sys.stderr)
        return 1
    except SchemaLoadError as error:
        print(f"error: instalación incompleta: {error}", file=sys.stderr)
        return 2
    except OSError as error:
        print(f"error: no se pudo leer {args.archivo}: {error}", file=sys.stderr)
        return 2

    try:
        repository = repository_factory(conninfo)
        if args.command == "diff":
            return _diff(document, repository)
        return _incorporate(document, repository)
    except InvalidConnectionString as error:
        print(f"error: {DATABASE_URL}: {error}", file=sys.stderr)
        return 2
    except PersistenceError as error:
        print(f"error: falló la base de datos: {error}", file=sys.stderr)
        return 2
    except Exception as error:
        print(f"error: {type(error).__name__}: {error}", file=sys.stderr)
        return 2


def _incorporate(document: Mapping[str, Any], repository: TimeZoneRepository) -> int:
    result = incorporate_snapshot(document, repository)
    if result.outcome is Outcome.REJECTED:
        print(f"RECHAZADO snapshot_version={result.snapshot_version}", file=sys.stderr)
        for violation in result.violations:
            print(f"  - {violation.rule}: {violation.message}", file=sys.stderr)
        return 1
    if result.outcome is Outcome.NOOP:
        print(f"NO-OP snapshot_version={result.snapshot_version} ya incorporado")
        return 0
    print(
        f"INCORPORADO snapshot_version={result.snapshot_version} "
        f"(locale_snapshot_version={result.locale_snapshot_version}; "
        f"country_snapshot_version={result.country_snapshot_version}; "
        f"tzdb_version={result.tzdb_version}; "
        f"{result.new_timezones} zonas nuevas, {result.updated_timezones} actualizadas, "
        f"{result.new_aliases} alias nuevos, {result.associations} asociaciones, "
        f"{result.localizations} localizaciones)"
    )
    return 0


def _diff(document: Mapping[str, Any], repository: TimeZoneRepository) -> int:
    result = preview_snapshot(document, repository)
    if result.outcome is Outcome.REJECTED:
        print(f"RECHAZADO snapshot_version={result.snapshot_version}", file=sys.stderr)
        for violation in result.violations:
            print(f"  - {violation.rule}: {violation.message}", file=sys.stderr)
        return 1
    if result.outcome is Outcome.NOOP:
        print(f"NO-OP snapshot_version={result.snapshot_version} ya incorporado: sin cambios")
        return 0
    print(f"DIFF snapshot_version={result.snapshot_version}: {len(result.lines)} cambio(s)")
    for line in result.lines:
        print(f"  {line}")
    return 0


if __name__ == "__main__":
    from gi_common_reference.bootstrap import (
        postgres_time_zones_repository,
        read_time_zones_snapshot,
    )

    raise SystemExit(
        main(
            repository_factory=postgres_time_zones_repository,
            snapshot_reader=read_time_zones_snapshot,
        )
    )
