"""Caso de uso: incorporar un snapshot de Administrative Subdivisions en una transacción."""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from gi_common_reference.subdivisions.domain.catalog import incoming_from, plan_catalog_changes
from gi_common_reference.subdivisions.domain.errors import ConstraintRejected
from gi_common_reference.subdivisions.domain.model import Violation
from gi_common_reference.subdivisions.domain.policy import RequiredLocales, SelectionProfile
from gi_common_reference.subdivisions.domain.ports import SubdivisionRepository
from gi_common_reference.subdivisions.domain.snapshot import evaluate_snapshot


class Outcome(StrEnum):
    INCORPORATED = "incorporated"
    NOOP = "noop"
    REJECTED = "rejected"


@dataclass(frozen=True)
class IncorporationResult:
    outcome: Outcome
    snapshot_version: int
    violations: tuple[Violation, ...] = ()
    new_subdivisions: int = 0
    updated: int = 0
    recodings: int = 0
    coverage: int = 0
    locale_snapshot_version: int | None = None
    country_snapshot_version: int | None = None


def incorporate_snapshot(
    document: Mapping[str, Any],
    repository: SubdivisionRepository,
    policy: RequiredLocales,
    profile: SelectionProfile,
) -> IncorporationResult:
    version: int = document["snapshot_version"]
    try:
        with repository.transaction() as tx:
            decision = evaluate_snapshot(document, tx.history())
            if decision.is_noop:
                return IncorporationResult(Outcome.NOOP, version)
            if decision.rejected:
                return IncorporationResult(Outcome.REJECTED, version, decision.violations)
            locales, countries = tx.locale_catalog(), tx.country_catalog()
            incoming = incoming_from(document)
            plan = plan_catalog_changes(
                incoming, tx.current_state(), locales, countries, policy, profile
            )
            if (
                plan.violations
                or locales.snapshot_version is None
                or countries.snapshot_version is None
            ):
                return IncorporationResult(Outcome.REJECTED, version, plan.violations)
            tx.insert_snapshot(
                document,
                locales.snapshot_version,
                countries.snapshot_version,
                policy.version,
                profile.version,
            )
            tx.insert_subdivisions(plan.new_subdivisions, version)
            tx.update_subdivisions(plan.updated_subdivisions, version)
            tx.record_recodings(plan.recodings, version)
            tx.insert_names(plan.new_names)
            tx.update_names(plan.updated_names)
            tx.insert_aliases(plan.new_aliases)
            tx.update_aliases(plan.updated_aliases)
            inserted = {s.subdivision_id for s in plan.new_subdivisions}
            changed = {s.subdivision_id for s in plan.updated_subdivisions}
            touched = {n.subdivision_id for n in (*plan.new_names, *plan.updated_names)}
            touched |= {a.subdivision_id for a in (*plan.new_aliases, *plan.updated_aliases)}
            tx.refresh_search_index(sorted(inserted | changed | touched))
            tx.insert_coverage(plan.coverage, version)
            tx.touch_subdivisions(sorted(touched - inserted - changed), version)
            tx.check_constraints()
    except ConstraintRejected as error:
        rule = "CA-1" if error.foreign else "RNF-5"
        message = f"la base de datos rechazó el estado final del catálogo: {error}"
        return IncorporationResult(Outcome.REJECTED, version, (Violation(rule, message),))
    return IncorporationResult(
        Outcome.INCORPORATED,
        version,
        new_subdivisions=len(plan.new_subdivisions),
        updated=(
            len(plan.updated_subdivisions) + len(plan.updated_names) + len(plan.updated_aliases)
        ),
        recodings=len(plan.recodings),
        coverage=len(plan.coverage),
        locale_snapshot_version=locales.snapshot_version,
        country_snapshot_version=countries.snapshot_version,
    )
