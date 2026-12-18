"""Diff legible de un snapshot de Administrative Subdivisions sin modificar el catálogo."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from gi_common_reference.subdivisions.application.incorporate import Outcome
from gi_common_reference.subdivisions.domain.catalog import (
    CatalogPlan,
    incoming_from,
    plan_catalog_changes,
)
from gi_common_reference.subdivisions.domain.model import (
    CatalogState,
    CoverageRecord,
    Violation,
)
from gi_common_reference.subdivisions.domain.policy import RequiredLocales, SelectionProfile
from gi_common_reference.subdivisions.domain.ports import SubdivisionRepository
from gi_common_reference.subdivisions.domain.snapshot import evaluate_snapshot


@dataclass(frozen=True)
class SnapshotDiff:
    lines: tuple[str, ...]


@dataclass(frozen=True)
class PreviewResult:
    outcome: Outcome
    snapshot_version: int
    violations: tuple[Violation, ...] = ()
    diff: SnapshotDiff | None = None


def preview_snapshot(
    document: Mapping[str, Any],
    repository: SubdivisionRepository,
    policy: RequiredLocales,
    profile: SelectionProfile,
) -> PreviewResult:
    version: int = document["snapshot_version"]
    with repository.inspect() as view:
        decision = evaluate_snapshot(document, view.history())
        if decision.is_noop:
            return PreviewResult(Outcome.NOOP, version)
        if decision.rejected:
            return PreviewResult(Outcome.REJECTED, version, decision.violations)
        locales, countries = view.locale_catalog(), view.country_catalog()
        current = view.current_state()
        incoming = incoming_from(document)
        plan = plan_catalog_changes(incoming, current, locales, countries, policy, profile)
        if (
            plan.violations
            or locales.snapshot_version is None
            or countries.snapshot_version is None
        ):
            return PreviewResult(Outcome.REJECTED, version, plan.violations)
        return PreviewResult(
            Outcome.INCORPORATED, version, diff=SnapshotDiff(tuple(_lines(plan, current)))
        )


def _lines(plan: CatalogPlan, current: CatalogState) -> list[str]:
    lines: list[str] = []
    for item in plan.new_subdivisions:
        lines.append(
            f"+ subdivisión {item.iso_code} {item.subdivision_id} ({item.category}, "
            f"{item.status}, vigencia {item.valid_from}..{item.valid_to or 'abierta'})"
        )
    published = {s.subdivision_id: s for s in current.subdivisions}
    for item in plan.updated_subdivisions:
        previous = published[item.subdivision_id]
        if previous.iso_code != item.iso_code:
            lines.append(
                f"~ subdivisión {item.subdivision_id}: código {previous.iso_code} → {item.iso_code}"
            )
        if previous.category != item.category:
            lines.append(
                f"~ subdivisión {item.iso_code}: categoría {previous.category} → {item.category}"
            )
        if previous.status != item.status:
            lines.append(f"~ subdivisión {item.iso_code}: estado {previous.status} → {item.status}")
        if (previous.valid_from, previous.valid_to) != (item.valid_from, item.valid_to):
            lines.append(
                f"~ subdivisión {item.iso_code}: vigencia "
                f"{previous.valid_from}..{previous.valid_to or 'abierta'} → "
                f"{item.valid_from}..{item.valid_to or 'abierta'}"
            )
        if previous.successor_subdivision_ids != item.successor_subdivision_ids:
            lines.append(
                f"~ subdivisión {item.iso_code}: sucesores "
                f"{list(previous.successor_subdivision_ids)} → "
                f"{list(item.successor_subdivision_ids)}"
            )
    for recoding in plan.recodings:
        lines.append(
            f"~ recodificación {recoding.subdivision_id}: {recoding.previous_code} → "
            f"{recoding.new_code}"
        )
    for name in plan.new_names:
        lines.append(f"+ nombre {name.subdivision_id}/{name.locale_id}: {name.name!r}")
    for name in plan.updated_names:
        lines.append(f"~ nombre {name.subdivision_id}/{name.locale_id}: {name.name!r}")
    for alias in plan.new_aliases:
        lines.append(f"+ alias {alias.subdivision_id}/{alias.locale_id}: {alias.alias!r}")
    for alias in plan.updated_aliases:
        lines.append(f"~ alias {alias.subdivision_id}/{alias.locale_id}: {alias.alias!r}")
    lines += _coverage_lines(plan.coverage, current.coverage)
    return lines


def _coverage_lines(
    incoming: tuple[CoverageRecord, ...], current: tuple[CoverageRecord, ...]
) -> list[str]:
    published = {item.country_id: item for item in current}
    lines: list[str] = []
    for item in incoming:
        previous = published.get(item.country_id)
        if previous is None:
            lines.append(f"+ cobertura {item.country_id}: {item.status} ({item.justification})")
        elif (previous.status, previous.justification) != (item.status, item.justification):
            lines.append(
                f"~ cobertura {item.country_id}: {previous.status} → {item.status} "
                f"({item.justification})"
            )
    return lines
