"""CLI de incorporación de Administrative Subdivisions (`incorporate` y `diff`)."""

import argparse
import io
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from gi_common_reference.subdivisions.application.diff import preview_snapshot
from gi_common_reference.subdivisions.application.incorporate import Outcome, incorporate_snapshot
from gi_common_reference.subdivisions.domain.errors import (
    InvalidConnectionString,
    PersistenceError,
    SchemaLoadError,
)
from gi_common_reference.subdivisions.domain.policy import RequiredLocales, SelectionProfile
from gi_common_reference.subdivisions.domain.ports import (
    ProfileLoader,
    SnapshotFormatError,
    SnapshotReader,
    SubdivisionRepository,
)

DATABASE_URL = "REFERENCE_DATABASE_URL"
RepositoryFactory = Callable[[str], SubdivisionRepository]
PolicyLoader = Callable[[], RequiredLocales]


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
    policy_loader: PolicyLoader,
    profile_loader: ProfileLoader,
) -> int:
    _tolerate_unencodable_output()
    parser = argparse.ArgumentParser(prog="subdivisions", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    incorporate = commands.add_parser("incorporate", help="incorporar un snapshot")
    incorporate.add_argument("archivo", type=Path, help="snapshot JSON producido por PREP")
    diff = commands.add_parser("diff", help="mostrar qué cambiaría un snapshot, sin escribir")
    diff.add_argument("archivo", type=Path, help="snapshot JSON producido por PREP")
    args = parser.parse_args(argv)

    env = os.environ if environ is None else environ
    conninfo = env.get(DATABASE_URL)
    if not conninfo:
        print(f"error: falta la variable de entorno {DATABASE_URL}", file=sys.stderr)
        return 2
    try:
        policy = policy_loader()
        profile = profile_loader()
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
            return _diff(document, repository, policy, profile)
        return _incorporate(document, repository, policy, profile)
    except InvalidConnectionString as error:
        print(f"error: {DATABASE_URL}: {error}", file=sys.stderr)
        return 2
    except PersistenceError as error:
        print(f"error: falló la base de datos: {error}", file=sys.stderr)
        return 2
    except Exception as error:
        print(f"error: {type(error).__name__}: {error}", file=sys.stderr)
        return 2


def _incorporate(
    document: Mapping[str, Any],
    repository: SubdivisionRepository,
    policy: RequiredLocales,
    profile: SelectionProfile,
) -> int:
    result = incorporate_snapshot(document, repository, policy, profile)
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
        f"{result.new_subdivisions} subdivisiones nuevas, {result.updated} actualizaciones, "
        f"{result.recodings} recodificaciones, {result.coverage} coberturas)"
    )
    return 0


def _diff(
    document: Mapping[str, Any],
    repository: SubdivisionRepository,
    policy: RequiredLocales,
    profile: SelectionProfile,
) -> int:
    result = preview_snapshot(document, repository, policy, profile)
    if result.outcome is Outcome.REJECTED:
        print(f"RECHAZADO snapshot_version={result.snapshot_version}", file=sys.stderr)
        for violation in result.violations:
            print(f"  - {violation.rule}: {violation.message}", file=sys.stderr)
        return 1
    if result.outcome is Outcome.NOOP or result.diff is None:
        print(f"NO-OP snapshot_version={result.snapshot_version} ya incorporado: sin cambios")
        return 0
    print(f"DIFF snapshot_version={result.snapshot_version}: {len(result.diff.lines)} cambio(s)")
    for line in result.diff.lines:
        print(f"  {line}")
    return 0


if __name__ == "__main__":
    from gi_common_reference.bootstrap import (
        postgres_subdivision_repository,
        read_subdivision_snapshot,
        subdivision_required_locales,
        subdivision_selection_profile,
    )

    raise SystemExit(
        main(
            repository_factory=postgres_subdivision_repository,
            snapshot_reader=read_subdivision_snapshot,
            policy_loader=subdivision_required_locales,
            profile_loader=subdivision_selection_profile,
        )
    )
