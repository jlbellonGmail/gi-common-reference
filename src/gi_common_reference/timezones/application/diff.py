"""Caso de uso: diff de solo lectura de un snapshot propuesto contra el catálogo aplicado."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from gi_common_reference.timezones.application.incorporate import Outcome
from gi_common_reference.timezones.domain.catalog import (
    CatalogPlan,
    incoming_from,
    plan_catalog_changes,
)
from gi_common_reference.timezones.domain.model import CatalogState, IncomingCatalog, Violation
from gi_common_reference.timezones.domain.ports import TimeZoneRepository
from gi_common_reference.timezones.domain.snapshot import evaluate_snapshot


@dataclass(frozen=True)
class PreviewResult:
    outcome: Outcome
    snapshot_version: int
    violations: tuple[Violation, ...] = ()
    lines: tuple[str, ...] = ()


def preview_snapshot(document: Mapping[str, Any], repository: TimeZoneRepository) -> PreviewResult:
    version: int = document["snapshot_version"]
    with repository.inspect() as view:
        decision = evaluate_snapshot(document, view.history())
        if decision.is_noop:
            return PreviewResult(Outcome.NOOP, version)
        if decision.rejected:
            return PreviewResult(Outcome.REJECTED, version, decision.violations)
        incoming = incoming_from(document)
        current = view.current_state()
        plan = plan_catalog_changes(
            incoming, current, view.locale_catalog(), view.country_catalog()
        )
    if not plan.ok:
        return PreviewResult(Outcome.REJECTED, version, plan.violations)
    return PreviewResult(
        Outcome.INCORPORATED, version, lines=tuple(_lines(incoming, plan, current))
    )


def _lines(incoming: IncomingCatalog, plan: CatalogPlan, current: CatalogState) -> list[str]:
    lines: list[str] = []
    for record in plan.new_timezones:
        lines.append(
            f"alta         zona {record.iana_name} ({record.timezone_id}): "
            f"{record.kind}, {record.status}"
        )
    previous = {r.timezone_id: r for r in current.timezones}
    for record in plan.updated_timezones:
        old = previous[record.timezone_id]
        changes = []
        if old.iana_name != record.iana_name:
            changes.append(f"nombre {old.iana_name} -> {record.iana_name}")
        if old.status != record.status:
            changes.append(f"status {old.status} -> {record.status}")
        if changes:
            lines.append(
                f"cambio       zona {record.iana_name} ({record.timezone_id}): "
                + ", ".join(changes)
            )
    current_aliases = {(a.alias.lower(), a.timezone_id) for a in current.aliases}
    for alias in plan.new_aliases:
        if (alias.alias.lower(), alias.timezone_id) not in current_aliases:
            lines.append(f"alias        {alias.alias} -> {alias.timezone_id}")
    old_assoc = {(a.country_id, a.timezone_id) for a in current.associations}
    new_assoc = {(a.country_id, a.timezone_id) for a in plan.associations}
    for country_id, timezone_id in sorted(new_assoc - old_assoc):
        lines.append(f"país-zona    alta {country_id} / {timezone_id}")
    for country_id, timezone_id in sorted(old_assoc - new_assoc):
        lines.append(f"país-zona    baja {country_id} / {timezone_id}")
    old_loc = {(loc.timezone_id, loc.locale_id): loc for loc in current.localizations}
    new_loc = {(loc.timezone_id, loc.locale_id): loc for loc in plan.localizations}
    for key in sorted(new_loc.keys() - old_loc.keys()):
        label = new_loc[key]
        lines.append(f"localización alta {key[0]} / {key[1]}: {label.label}")
    for key in sorted(old_loc.keys() - new_loc.keys()):
        lines.append(f"localización baja {key[0]} / {key[1]}")
    for key in sorted(old_loc.keys() & new_loc.keys()):
        if old_loc[key] != new_loc[key]:
            lines.append(
                f"localización cambio {key[0]} / {key[1]}: "
                f"{old_loc[key].label} -> {new_loc[key].label}"
            )
    if incoming.tzdb.version:
        lines.insert(0, f"tzdb         versión {incoming.tzdb.version} ({incoming.tzdb.profile})")
    return lines
