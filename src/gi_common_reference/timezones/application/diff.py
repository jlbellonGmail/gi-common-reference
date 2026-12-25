"""Caso de uso: diff de solo lectura de un snapshot propuesto contra el catálogo aplicado.

Además del catálogo, muestra lo que cambiaría en los metadatos publicados en `/version`: tzdb,
procedencia y versiones de Locale y Countries (las vigentes, que son las que registraría la
incorporación).
"""

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, fields
from typing import Any

from gi_common_reference.timezones.application.incorporate import Outcome
from gi_common_reference.timezones.domain.catalog import (
    CatalogPlan,
    incoming_from,
    plan_catalog_changes,
)
from gi_common_reference.timezones.domain.model import (
    CatalogState,
    IncomingCatalog,
    ProvenanceSource,
    Publication,
    TzdbInfo,
    Violation,
)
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
        locales, countries = view.locale_catalog(), view.country_catalog()
        plan = plan_catalog_changes(incoming, current, locales, countries)
    if not plan.ok:
        return PreviewResult(Outcome.REJECTED, version, plan.violations)
    lines = _publication_lines(
        current.publication,
        incoming,
        {
            "locale_snapshot_version": locales.snapshot_version,
            "country_snapshot_version": countries.snapshot_version,
        },
    )
    lines += _lines(incoming, plan, current)
    return PreviewResult(Outcome.INCORPORATED, version, lines=tuple(lines))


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
    old_assoc = {(a.country_id, a.timezone_id): a.source for a in current.associations}
    new_assoc = {(a.country_id, a.timezone_id): a.source for a in plan.associations}
    for country_id, timezone_id in sorted(new_assoc.keys() - old_assoc.keys()):
        lines.append(f"país-zona    alta {country_id} / {timezone_id}")
    for country_id, timezone_id in sorted(old_assoc.keys() - new_assoc.keys()):
        lines.append(f"país-zona    baja {country_id} / {timezone_id}")
    for key in sorted(old_assoc.keys() & new_assoc.keys()):
        if old_assoc[key] != new_assoc[key]:
            lines.append(
                f"país-zona    cambio {key[0]} / {key[1]}: "
                f"source {old_assoc[key]} -> {new_assoc[key]}"
            )
    old_loc = {(loc.timezone_id, loc.locale_id): loc for loc in current.localizations}
    new_loc = {(loc.timezone_id, loc.locale_id): loc for loc in plan.localizations}
    for key in sorted(new_loc.keys() - old_loc.keys()):
        label = new_loc[key]
        lines.append(f"localización alta {key[0]} / {key[1]}: {label.label}")
    for key in sorted(old_loc.keys() - new_loc.keys()):
        lines.append(f"localización baja {key[0]} / {key[1]}")
    for key in sorted(old_loc.keys() & new_loc.keys()):
        before, after = old_loc[key], new_loc[key]
        changes = []
        if before.label != after.label:
            changes.append(f"label {before.label} -> {after.label}")
        if before.search_terms != after.search_terms:
            old_terms, new_terms = list(before.search_terms), list(after.search_terms)
            changes.append(f"términos {old_terms} -> {new_terms}")
        if before.source != after.source:
            changes.append(f"source {before.source} -> {after.source}")
        if changes:
            lines.append(f"localización cambio {key[0]} / {key[1]}: " + ", ".join(changes))
    return lines


def _publication_lines(
    old: Publication | None, new: IncomingCatalog, dependencies: Mapping[str, int | None]
) -> list[str]:
    lines = _tzdb_lines(None if old is None else old.tzdb, new.tzdb)
    for name, version in dependencies.items():
        if old is None:
            lines.append(f"dependencia  alta {name} {version}")
        elif getattr(old, name) != version:
            lines.append(f"dependencia  cambio {name} {getattr(old, name)} -> {version}")
    sources = () if old is None else old.provenance.sources
    return lines + _provenance_lines(sources, new.provenance.sources)


def _provenance_lines(
    old: tuple[ProvenanceSource, ...], new: tuple[ProvenanceSource, ...]
) -> list[str]:
    """Fuentes agregadas, quitadas o cambiadas, identificadas por rol y nombre."""
    removed, added = Counter(old) - Counter(new), Counter(new) - Counter(old)
    keys = sorted({(s.role, s.name) for s in [*removed, *added]})
    lines: list[str] = []
    for role, name in keys:
        before = [s for s in removed.elements() if (s.role, s.name) == (role, name)]
        after = [s for s in added.elements() if (s.role, s.name) == (role, name)]
        if len(before) == 1 and len(after) == 1:
            changes = ", ".join(
                f"{f.name} {getattr(before[0], f.name)} -> {getattr(after[0], f.name)}"
                for f in fields(ProvenanceSource)
                if getattr(before[0], f.name) != getattr(after[0], f.name)
            )
            lines.append(f"procedencia  cambio {role} / {name}: {changes}")
            continue
        for verb, group in (("baja", before), ("alta", after)):
            for s in group:
                lines.append(
                    f"procedencia  {verb} {role} / {name}: edition {s.edition}, "
                    f"retrieved_at {s.retrieved_at}, location {s.location}, "
                    f"checksum {s.checksum}, license {s.license}"
                )
    return lines


def _tzdb_lines(old: TzdbInfo | None, new: TzdbInfo) -> list[str]:
    if old is None:
        return [f"tzdb         alta versión {new.version} ({new.profile})"]
    changes = []
    if old.version != new.version:
        changes.append(f"versión {old.version} -> {new.version}")
    if old.profile != new.profile:
        changes.append(f"perfil {old.profile} -> {new.profile}")
    old_files = {f.name: f.sha256 for f in old.files}
    new_files = {f.name: f.sha256 for f in new.files}
    changed = sorted(
        name
        for name in old_files.keys() | new_files.keys()
        if old_files.get(name) != new_files.get(name)
    )
    if changed:
        changes.append("archivos " + ", ".join(changed))
    return ["tzdb         cambio " + "; ".join(changes)] if changes else []
