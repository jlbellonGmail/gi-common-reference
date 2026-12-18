"""Validación pura de un snapshot de Administrative Subdivisions."""

import re
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from gi_common_reference.subdivisions.domain.codes import (
    is_valid_date,
    is_valid_iso_code,
    normalize_search,
)
from gi_common_reference.subdivisions.domain.model import (
    COVERAGE_STATUSES,
    STATUSES,
    AliasRecord,
    CatalogState,
    CountryCatalog,
    CoverageRecord,
    LocaleCatalog,
    NameRecord,
    Reassignment,
    Recoding,
    SubdivisionRecord,
    Violation,
)
from gi_common_reference.subdivisions.domain.policy import RequiredLocales, SelectionProfile

UUID_FORMAT = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
PROVENANCE_SOURCE_FIELDS = (
    "role",
    "name",
    "edition",
    "retrieved_at",
    "location",
    "checksum",
    "license",
)


@dataclass(frozen=True)
class IncomingCatalog:
    subdivisions: tuple[SubdivisionRecord, ...] = ()
    names: tuple[NameRecord, ...] = ()
    aliases: tuple[AliasRecord, ...] = ()
    coverage: tuple[CoverageRecord, ...] = ()
    recodings: tuple[Recoding, ...] = ()
    reassignments: tuple[Reassignment, ...] = ()
    country_snapshot_version: int = 0
    selection_profile_version: int = 0
    provenance: Any = None


@dataclass(frozen=True)
class CatalogPlan:
    violations: tuple[Violation, ...] = ()
    new_subdivisions: tuple[SubdivisionRecord, ...] = ()
    updated_subdivisions: tuple[SubdivisionRecord, ...] = ()
    recodings: tuple[Recoding, ...] = ()
    new_names: tuple[NameRecord, ...] = ()
    updated_names: tuple[NameRecord, ...] = ()
    new_aliases: tuple[AliasRecord, ...] = ()
    updated_aliases: tuple[AliasRecord, ...] = ()
    coverage: tuple[CoverageRecord, ...] = ()

    @property
    def ok(self) -> bool:
        return not self.violations

    @property
    def is_empty(self) -> bool:
        return self.ok and not any(
            (
                self.new_subdivisions,
                self.updated_subdivisions,
                self.recodings,
                self.new_names,
                self.updated_names,
                self.new_aliases,
                self.updated_aliases,
            )
        )


def incoming_from(document: Mapping[str, Any]) -> IncomingCatalog:
    return IncomingCatalog(
        subdivisions=tuple(
            SubdivisionRecord(
                _text(item.get("subdivision_id")),
                _text(item.get("country_id")),
                _text(item.get("iso_code")),
                _text(item.get("category")),
                _text(item.get("status")),
                _text(item.get("valid_from")),
                _optional(item.get("valid_to")),
                _successors(item.get("successor_subdivision_ids")),
            )
            for item in document.get("subdivisions", ())
        ),
        names=tuple(
            NameRecord(
                _text(item.get("subdivision_id")),
                _text(item.get("locale_id")),
                _text(item.get("name")),
            )
            for item in document.get("subdivision_names", ())
        ),
        aliases=tuple(
            AliasRecord(
                _text(item.get("subdivision_id")),
                _text(item.get("locale_id")),
                _text(item.get("alias")),
            )
            for item in document.get("subdivision_aliases", ())
        ),
        coverage=tuple(
            CoverageRecord(
                _text(item.get("country_id")),
                _text(item.get("status")),
                _text(item.get("justification")),
            )
            for item in document.get("coverage", ())
        ),
        recodings=tuple(
            Recoding(
                _text(item.get("subdivision_id")),
                _code(item.get("previous")),
                _code(item.get("new")),
                item.get("provenance"),
            )
            for item in document.get("recodings", ())
        ),
        reassignments=tuple(
            Reassignment(
                _text(item.get("subdivision_id")),
                _text(item.get("code")),
                item.get("provenance"),
            )
            for item in document.get("code_reassignments", ())
        ),
        country_snapshot_version=_integer(document.get("country_snapshot_version")),
        selection_profile_version=_integer(document.get("selection_profile_version")),
        provenance=document.get("provenance"),
    )


@dataclass
class _Context:
    incoming: IncomingCatalog
    current: CatalogState
    locales: LocaleCatalog
    countries: CountryCatalog
    policy: RequiredLocales
    profile: SelectionProfile
    published: dict[str, SubdivisionRecord] = field(default_factory=dict)
    country_by_id: dict[str, Any] = field(default_factory=dict)
    locale_by_id: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.published = {s.subdivision_id: s for s in self.current.subdivisions}
        self.country_by_id = {c.country_id: c for c in self.countries.countries}
        self.locale_by_id = {item.locale_id: item for item in self.locales.locales}


Check = Callable[[_Context], list[Violation]]


def plan_catalog_changes(
    incoming: IncomingCatalog,
    current: CatalogState,
    locales: LocaleCatalog,
    countries: CountryCatalog,
    policy: RequiredLocales,
    profile: SelectionProfile,
) -> CatalogPlan:
    context = _Context(incoming, current, locales, countries, policy, profile)
    checks: tuple[Check, ...] = (
        _check_context,
        _check_identity,
        _check_codes,
        _check_lifecycle,
        _check_localization,
        _check_coverage,
        _check_provenance,
    )
    for check in checks:
        violations = check(context)
        if violations:
            return CatalogPlan(violations=tuple(violations))
    return _plan(incoming, current)


def _check_context(context: _Context) -> list[Violation]:
    violations: list[Violation] = []
    if context.locales.snapshot_version is None:
        violations.append(
            Violation("CA-1", "el catálogo Locale no tiene ningún snapshot incorporado")
        )
    else:
        for required in context.policy.locales:
            found = context.locale_by_id.get(required.locale_id)
            if found is None:
                violations.append(
                    Violation(
                        "CA-1",
                        f"el locale obligatorio {required.code} ({required.locale_id}) no existe",
                    )
                )
            elif found.code != required.code:
                violations.append(
                    Violation(
                        "CA-1",
                        f"el locale obligatorio {required.locale_id} tiene código {found.code}, "
                        f"no {required.code}",
                    )
                )
            elif found.status != "active":
                violations.append(
                    Violation(
                        "CA-1",
                        f"el locale obligatorio {required.code} ({required.locale_id}) es inactive",
                    )
                )

    if context.countries.snapshot_version is None:
        violations.append(
            Violation("CA-1", "el catálogo Countries no tiene ningún snapshot incorporado")
        )
    else:
        declared = context.incoming.country_snapshot_version
        current = context.countries.snapshot_version
        if declared > current:
            violations.append(
                Violation(
                    "CA-1",
                    f"la versión {declared} de Countries declarada es posterior a la vigente "
                    f"({current})",
                )
            )
        elif declared not in context.countries.incorporated_versions:
            violations.append(
                Violation(
                    "CA-1",
                    f"la versión {declared} de Countries declarada no está incorporada",
                )
            )
    if context.incoming.selection_profile_version != context.profile.version:
        violations.append(
            Violation(
                "CA-4",
                f"selection_profile_version {context.incoming.selection_profile_version} no "
                f"coincide con el perfil empaquetado v{context.profile.version}",
            )
        )
    known_alpha2 = {country.alpha2 for country in context.countries.countries}
    for override in context.profile.country_profiles:
        if override.alpha2 not in known_alpha2:
            violations.append(
                Violation(
                    "CA-4",
                    f"el perfil de selección referencia alpha2 {override.alpha2!r}, que no "
                    "existe en el catálogo Countries",
                )
            )
    return violations


def _check_identity(context: _Context) -> list[Violation]:
    violations: list[Violation] = []
    incoming = context.incoming
    counts = Counter(s.subdivision_id for s in incoming.subdivisions)
    for subdivision_id, count in sorted(counts.items()):
        if count > 1:
            violations.append(
                Violation(
                    "CA-2",
                    f"el subdivision_id {subdivision_id!r} está repetido en el snapshot",
                )
            )
    for subdivision in incoming.subdivisions:
        if subdivision.subdivision_id in context.published:
            continue
        if not UUID_FORMAT.fullmatch(subdivision.subdivision_id):
            violations.append(
                Violation(
                    "CA-2",
                    f"subdivisión nueva {subdivision.iso_code}: su subdivision_id "
                    f"{subdivision.subdivision_id!r} no es un UUID en minúsculas",
                )
            )
    for subdivision_id, published in sorted(context.published.items()):
        if subdivision_id not in counts:
            violations.append(
                Violation(
                    "CA-2",
                    f"falta la subdivisión publicada {subdivision_id} ({published.iso_code})",
                )
            )
    pairs = {(n.subdivision_id, n.locale_id) for n in incoming.names}
    for name in context.current.names:
        if (name.subdivision_id, name.locale_id) not in pairs:
            violations.append(
                Violation(
                    "CA-2",
                    f"falta el nombre publicado de la subdivisión {name.subdivision_id} en el "
                    f"locale {name.locale_id}",
                )
            )
    alias_keys = {
        (a.subdivision_id, a.locale_id, normalize_search(a.alias)) for a in incoming.aliases
    }
    for alias in context.current.aliases:
        if (alias.subdivision_id, alias.locale_id, normalize_search(alias.alias)) not in alias_keys:
            violations.append(
                Violation(
                    "CA-2",
                    f"falta el alias publicado {alias.alias!r} de la subdivisión "
                    f"{alias.subdivision_id}",
                )
            )
    return violations


def _check_codes(context: _Context) -> list[Violation]:
    violations: list[Violation] = []
    for subdivision in context.incoming.subdivisions:
        if not is_valid_iso_code(subdivision.iso_code):
            violations.append(
                Violation(
                    "CA-1",
                    f"subdivisión {subdivision.subdivision_id}: iso_code "
                    f"{subdivision.iso_code!r} no tiene formato ISO 3166-2 completo",
                )
            )
    if violations:
        return violations
    violations += _check_country_coherence(context)
    violations += _check_recodings(context)
    violations += _check_reassignments(context)
    violations += _check_code_uniqueness(context)
    return violations


def _check_country_coherence(context: _Context) -> list[Violation]:
    violations: list[Violation] = []
    for subdivision in context.incoming.subdivisions:
        country = context.country_by_id.get(subdivision.country_id)
        if country is None:
            violations.append(
                Violation(
                    "CA-1",
                    f"subdivisión {subdivision.subdivision_id}: country_id "
                    f"{subdivision.country_id} no existe en Countries",
                )
            )
            continue
        prefix = subdivision.iso_code[:2]
        if prefix != country.alpha2:
            violations.append(
                Violation(
                    "CA-1",
                    f"subdivisión {subdivision.subdivision_id}: el código {subdivision.iso_code} "
                    f"no corresponde al país {country.alpha2}",
                )
            )
        published = context.published.get(subdivision.subdivision_id)
        if published is not None and published.country_id != subdivision.country_id:
            violations.append(
                Violation(
                    "CA-2",
                    f"subdivisión {subdivision.subdivision_id}: no puede cambiar de país "
                    "conservando la identidad; un cambio territorial requiere sucesores o una "
                    "nueva identidad",
                )
            )
    return violations


def _check_recodings(context: _Context) -> list[Violation]:
    violations: list[Violation] = []
    final = {s.subdivision_id: s for s in context.incoming.subdivisions}
    declared: set[str] = set()
    for item in context.incoming.recodings:
        label = f"recodificación de la subdivisión {item.subdivision_id}"
        if item.subdivision_id in declared:
            violations.append(Violation("CA-2", f"{label}: declarada más de una vez"))
            continue
        declared.add(item.subdivision_id)
        published = context.published.get(item.subdivision_id)
        if published is None:
            violations.append(Violation("CA-2", f"{label}: la subdivisión no está publicada"))
            continue
        if not is_valid_iso_code(item.previous_code) or not is_valid_iso_code(item.new_code):
            violations.append(Violation("CA-1", f"{label}: código con formato inválido"))
        if not _has_provenance(item.provenance):
            violations.append(Violation("CA-2", f"{label}: no tiene provenance"))
        if item.previous_code != published.iso_code:
            violations.append(
                Violation(
                    "CA-2",
                    f"{label}: declara anterior {item.previous_code!r}, vigente "
                    f"{published.iso_code!r}",
                )
            )
        if item.previous_code == item.new_code:
            violations.append(Violation("CA-2", f"{label}: no cambia el código"))
        incoming = final.get(item.subdivision_id)
        if incoming is not None and incoming.iso_code != item.new_code:
            violations.append(
                Violation(
                    "CA-2",
                    f"{label}: declara nuevo {item.new_code!r}, snapshot trae "
                    f"{incoming.iso_code!r}",
                )
            )
    for subdivision_id, published in sorted(context.published.items()):
        incoming = final.get(subdivision_id)
        if incoming is None or incoming.iso_code == published.iso_code:
            continue
        if subdivision_id not in declared:
            violations.append(
                Violation(
                    "CA-2",
                    f"subdivisión {subdivision_id}: cambia {published.iso_code} por "
                    f"{incoming.iso_code} sin declarar recodificación",
                )
            )
    return violations


def _check_reassignments(context: _Context) -> list[Violation]:
    holders: dict[str, set[str]] = {}
    for holder in context.published.values():
        holders.setdefault(holder.iso_code, set()).add(holder.subdivision_id)
    for code, subdivision_id in context.current.historical_codes:
        holders.setdefault(code, set()).add(subdivision_id)
    needed: set[tuple[str, str]] = set()
    for subdivision in context.incoming.subdivisions:
        published = context.published.get(subdivision.subdivision_id)
        if published is not None and published.iso_code == subdivision.iso_code:
            continue
        if holders.get(subdivision.iso_code, set()) - {subdivision.subdivision_id}:
            needed.add((subdivision.subdivision_id, subdivision.iso_code))
    violations: list[Violation] = []
    declared: set[tuple[str, str]] = set()
    for item in context.incoming.reassignments:
        key = (item.subdivision_id, item.code)
        label = f"reasignación del código {item.code} a {item.subdivision_id}"
        if key in declared:
            violations.append(Violation("CA-2", f"{label}: declarada más de una vez"))
        elif key not in needed:
            violations.append(Violation("CA-2", f"{label}: no corresponde"))
        elif not _has_provenance(item.provenance):
            violations.append(Violation("CA-2", f"{label}: no tiene provenance"))
        declared.add(key)
    for subdivision_id, code in sorted(needed - declared):
        violations.append(
            Violation(
                "CA-2",
                f"la subdivisión {subdivision_id} recibe el código {code}, vigente o histórico "
                "de otra, sin declarar la reasignación",
            )
        )
    return violations


def _check_code_uniqueness(context: _Context) -> list[Violation]:
    violations: list[Violation] = []
    active = [s for s in context.incoming.subdivisions if s.status == "active"]
    counts = Counter(s.iso_code for s in active)
    for code, count in sorted(counts.items()):
        if count > 1:
            violations.append(
                Violation("CA-1", f"{count} subdivisiones active comparten el código {code}")
            )
    by_code: dict[str, list[SubdivisionRecord]] = {}
    for subdivision in context.incoming.subdivisions:
        by_code.setdefault(subdivision.iso_code, []).append(subdivision)
    for code, items in sorted(by_code.items()):
        if len(items) < 2:
            continue
        for index, first in enumerate(items):
            for second in items[index + 1 :]:
                if _overlaps(first, second):
                    violations.append(
                        Violation(
                            "CA-1",
                            f"colisión temporal del código {code} entre {first.subdivision_id} "
                            f"y {second.subdivision_id}",
                        )
                    )
    return violations


def _overlaps(first: SubdivisionRecord, second: SubdivisionRecord) -> bool:
    if not (
        is_valid_date(first.valid_from)
        and is_valid_date(second.valid_from)
        and (first.valid_to is None or is_valid_date(first.valid_to))
        and (second.valid_to is None or is_valid_date(second.valid_to))
    ):
        return False
    first_start = date.fromisoformat(first.valid_from)
    first_end = date.max if first.valid_to is None else date.fromisoformat(first.valid_to)
    second_start = date.fromisoformat(second.valid_from)
    second_end = date.max if second.valid_to is None else date.fromisoformat(second.valid_to)
    return first_start < second_end and second_start < first_end


def _check_lifecycle(context: _Context) -> list[Violation]:
    violations: list[Violation] = []
    for subdivision in context.incoming.subdivisions:
        label = f"subdivisión {subdivision.subdivision_id} ({subdivision.iso_code})"
        if subdivision.status not in STATUSES:
            violations.append(Violation("CA-1", f"{label}: status {subdivision.status!r} inválido"))
        if not _is_trimmed(subdivision.category):
            violations.append(
                Violation(
                    "CA-1", f"{label}: categoría {subdivision.category!r} vacía o con espacios"
                )
            )
        country = context.country_by_id.get(subdivision.country_id)
        if country is not None:
            included, excluded = context.profile.for_country(country.alpha2)
            if subdivision.category in excluded:
                violations.append(
                    Violation(
                        "CA-4",
                        f"{label}: categoría {subdivision.category!r} excluida por el perfil de "
                        f"{country.alpha2}",
                    )
                )
            elif subdivision.category not in included:
                violations.append(
                    Violation(
                        "CA-4",
                        f"{label}: categoría {subdivision.category!r} no incluida en el perfil "
                        f"de {country.alpha2}",
                    )
                )
        if not is_valid_date(subdivision.valid_from):
            violations.append(
                Violation("CA-1", f"{label}: valid_from {subdivision.valid_from!r} inválido")
            )
        if subdivision.valid_to is not None and not is_valid_date(subdivision.valid_to):
            violations.append(
                Violation("CA-1", f"{label}: valid_to {subdivision.valid_to!r} inválido")
            )
        if subdivision.status == "active" and subdivision.valid_to is not None:
            violations.append(Violation("CA-1", f"{label}: active no puede tener valid_to"))
        if subdivision.status == "inactive":
            if subdivision.valid_to is None:
                violations.append(Violation("CA-1", f"{label}: inactive requiere valid_to"))
            elif is_valid_date(subdivision.valid_from) and is_valid_date(subdivision.valid_to):
                if date.fromisoformat(subdivision.valid_to) <= date.fromisoformat(
                    subdivision.valid_from
                ):
                    violations.append(
                        Violation("CA-1", f"{label}: valid_to debe ser posterior a valid_from")
                    )
    violations += _check_successors(context)
    return violations


def _check_successors(context: _Context) -> list[Violation]:
    substitutions = context.incoming.subdivisions
    ids = {s.subdivision_id for s in substitutions}
    violations: list[Violation] = []
    for subdivision in substitutions:
        successors = subdivision.successor_subdivision_ids
        if not successors:
            continue
        label = f"subdivisión {subdivision.subdivision_id}"
        if subdivision.status == "active":
            violations.append(Violation("CA-2", f"{label}: active no puede tener sucesores"))
        for repeated in sorted({s for s in successors if successors.count(s) > 1}):
            violations.append(Violation("CA-2", f"{label}: sucesor {repeated!r} repetido"))
        for target in dict.fromkeys(successors):
            if target == "":
                violations.append(Violation("CA-2", f"{label}: un sucesor no es string"))
            elif target == subdivision.subdivision_id:
                violations.append(Violation("CA-2", f"{label}: sucesor a sí misma"))
            elif target not in ids:
                violations.append(Violation("CA-2", f"{label}: sucesor {target} no existe"))
    graph = {
        s.subdivision_id: tuple(dict.fromkeys(s.successor_subdivision_ids)) for s in substitutions
    }
    reported: set[str] = set()
    for start in sorted(graph):
        cycle = _cycle_from(start, graph)
        if cycle and not reported.intersection(cycle):
            reported.update(cycle)
            path = " → ".join([*cycle, cycle[0]])
            violations.append(Violation("CA-2", f"ciclo de sucesores: {path}"))
    return violations


def _cycle_from(start: str, graph: Mapping[str, tuple[str, ...]]) -> list[str]:
    stack: list[str] = []
    done: set[str] = set()

    def visit(node: str) -> list[str]:
        if node in stack:
            cycle = stack[stack.index(node) :]
            return [] if len(cycle) == 1 else cycle
        if node in done or node not in graph:
            return []
        stack.append(node)
        for successor in graph[node]:
            found = visit(successor)
            if found:
                return found
        stack.pop()
        done.add(node)
        return []

    return visit(start)


def _check_localization(context: _Context) -> list[Violation]:
    violations: list[Violation] = []
    names = context.incoming.names
    subdivision_ids = {s.subdivision_id for s in context.incoming.subdivisions}
    published_pairs = {(n.subdivision_id, n.locale_id) for n in context.current.names}
    for (subdivision_id, locale_id), count in sorted(
        Counter((n.subdivision_id, n.locale_id) for n in names).items()
    ):
        if count > 1:
            violations.append(
                Violation(
                    "CA-1",
                    f"la subdivisión {subdivision_id} tiene {count} nombres en {locale_id}",
                )
            )
    for name in names:
        where = f"nombre de {name.subdivision_id} en {name.locale_id}"
        if name.subdivision_id not in subdivision_ids:
            violations.append(Violation("CA-1", f"{where}: la subdivisión no está en el snapshot"))
        locale = context.locale_by_id.get(name.locale_id)
        if locale is None:
            violations.append(Violation("CA-1", f"{where}: el locale no existe"))
        elif (
            locale.status != "active"
            and (name.subdivision_id, name.locale_id) not in published_pairs
        ):
            violations.append(Violation("CA-1", f"{where}: nombre nuevo con locale inactive"))
        if not _is_trimmed(name.name):
            violations.append(
                Violation("CA-1", f"{where}: name {name.name!r} vacío o con espacios al borde")
            )
    pairs = {(n.subdivision_id, n.locale_id) for n in names}
    for subdivision_id in sorted(subdivision_ids):
        for required in context.policy.locales:
            if (subdivision_id, required.locale_id) not in pairs:
                violations.append(
                    Violation(
                        "CA-1",
                        f"la subdivisión {subdivision_id} no tiene name en el locale obligatorio "
                        f"{required.code} ({required.locale_id})",
                    )
                )

    aliases = context.incoming.aliases
    published_alias_keys = {
        (a.subdivision_id, a.locale_id, normalize_search(a.alias)) for a in context.current.aliases
    }
    alias_counts = Counter(
        (a.subdivision_id, a.locale_id, normalize_search(a.alias)) for a in aliases
    )
    for (subdivision_id, locale_id, normalized), count in sorted(alias_counts.items()):
        if count > 1:
            violations.append(
                Violation(
                    "CA-1",
                    f"la subdivisión {subdivision_id} repite {count} veces el alias "
                    f"{normalized!r} en {locale_id}",
                )
            )
    for alias in aliases:
        normalized = normalize_search(alias.alias)
        where = f"alias {alias.alias!r} de {alias.subdivision_id}"
        if alias.subdivision_id not in subdivision_ids:
            violations.append(Violation("CA-1", f"{where}: la subdivisión no está en el snapshot"))
        locale = context.locale_by_id.get(alias.locale_id)
        if locale is None:
            violations.append(Violation("CA-1", f"{where}: el locale no existe"))
        elif (
            locale.status != "active"
            and (
                alias.subdivision_id,
                alias.locale_id,
                normalized,
            )
            not in published_alias_keys
        ):
            violations.append(Violation("CA-1", f"{where}: alias nuevo con locale inactive"))
        if not _is_trimmed(alias.alias) or not normalized:
            violations.append(Violation("CA-1", f"{where}: alias vacío o con espacios al borde"))
    return violations


def _check_coverage(context: _Context) -> list[Violation]:
    violations: list[Violation] = []
    coverage = context.incoming.coverage
    country_ids = set(context.country_by_id)
    counts = Counter(item.country_id for item in coverage)
    for country_id, count in sorted(counts.items()):
        if count > 1:
            violations.append(
                Violation(
                    "CA-4",
                    f"cobertura repetida {count} veces para el país {country_id}",
                )
            )
    covered = set(counts)
    for country_id in sorted(country_ids - covered):
        violations.append(
            Violation("CA-4", f"falta la cobertura del país {country_id} en el snapshot")
        )
    subdivisions_by_country: dict[str, list[SubdivisionRecord]] = {}
    for subdivision in context.incoming.subdivisions:
        subdivisions_by_country.setdefault(subdivision.country_id, []).append(subdivision)
    for item in coverage:
        where = f"cobertura del país {item.country_id}"
        if item.country_id not in country_ids:
            violations.append(Violation("CA-4", f"{where}: el país no existe en Countries"))
            continue
        if item.status not in COVERAGE_STATUSES:
            violations.append(Violation("CA-4", f"{where}: status {item.status!r} inválido"))
        if not _is_trimmed(item.justification):
            violations.append(Violation("CA-4", f"{where}: falta justificación"))
        items = subdivisions_by_country.get(item.country_id, [])
        if item.status == "complete" and not any(
            subdivision.status == "active" for subdivision in items
        ):
            violations.append(
                Violation("CA-4", f"{where}: complete sin ninguna subdivisión active")
            )
        if item.status in ("pending", "not_applicable") and items:
            violations.append(
                Violation(
                    "CA-4",
                    f"{where}: {item.status} no puede tener subdivisiones cargadas",
                )
            )
    for country_id in sorted(subdivisions_by_country):
        row = next((c for c in coverage if c.country_id == country_id), None)
        if row is not None and row.status != "complete" and row.status in COVERAGE_STATUSES:
            violations.append(
                Violation(
                    "CA-4",
                    f"el país {country_id} tiene subdivisiones pero su cobertura es {row.status!r}",
                )
            )
    return violations


def _check_provenance(context: _Context) -> list[Violation]:
    provenance = context.incoming.provenance
    sources = provenance.get("sources") if isinstance(provenance, Mapping) else None
    if not isinstance(sources, list) or not sources:
        return [Violation("CA-6", "el snapshot no declara fuentes en su procedencia")]
    violations: list[Violation] = []
    roles: set[str] = set()
    for index, source in enumerate(sources):
        if not isinstance(source, Mapping):
            violations.append(Violation("CA-6", f"la fuente #{index + 1} no es un objeto"))
            continue
        label = f"fuente #{index + 1} ({source.get('name') or 'sin nombre'})"
        for field_name in PROVENANCE_SOURCE_FIELDS:
            value = source.get(field_name)
            if not isinstance(value, str) or not value.strip():
                violations.append(Violation("CA-6", f"{label}: falta {field_name}"))
        role = source.get("role")
        if isinstance(role, str) and role.strip():
            roles.add(role)
    required = {"identity", "names", "coverage"}
    if context.incoming.aliases:
        required.add("aliases")
    for role in sorted(required - roles):
        violations.append(Violation("CA-6", f"falta la fuente con rol {role}"))
    conflicts = provenance.get("unresolved_conflicts") if isinstance(provenance, Mapping) else None
    if not isinstance(conflicts, list):
        violations.append(Violation("CA-6", "la procedencia no declara unresolved_conflicts"))
    elif conflicts:
        violations.append(
            Violation(
                "CA-6",
                f"el snapshot declara {len(conflicts)} conflicto(s) entre fuentes sin resolver",
            )
        )
    return violations


def _plan(incoming: IncomingCatalog, current: CatalogState) -> CatalogPlan:
    published = {s.subdivision_id: s for s in current.subdivisions}
    new_names, updated_names = _name_changes(incoming.names, current.names)
    new_aliases, updated_aliases = _alias_changes(incoming.aliases, current.aliases)
    return CatalogPlan(
        new_subdivisions=tuple(
            s for s in incoming.subdivisions if s.subdivision_id not in published
        ),
        updated_subdivisions=tuple(
            s
            for s in incoming.subdivisions
            if s.subdivision_id in published and s != published[s.subdivision_id]
        ),
        recodings=incoming.recodings,
        new_names=new_names,
        updated_names=updated_names,
        new_aliases=new_aliases,
        updated_aliases=updated_aliases,
        coverage=incoming.coverage,
    )


def _name_changes(
    incoming: Iterable[NameRecord], published: Iterable[NameRecord]
) -> tuple[tuple[NameRecord, ...], tuple[NameRecord, ...]]:
    current = {(n.subdivision_id, n.locale_id): n for n in published}
    new = tuple(n for n in incoming if (n.subdivision_id, n.locale_id) not in current)
    updated = tuple(
        n
        for n in incoming
        if (n.subdivision_id, n.locale_id) in current
        and current[(n.subdivision_id, n.locale_id)] != n
    )
    return new, updated


def _alias_changes(
    incoming: Iterable[AliasRecord], published: Iterable[AliasRecord]
) -> tuple[tuple[AliasRecord, ...], tuple[AliasRecord, ...]]:
    current = {(a.subdivision_id, a.locale_id, normalize_search(a.alias)): a for a in published}
    new = tuple(
        a
        for a in incoming
        if (a.subdivision_id, a.locale_id, normalize_search(a.alias)) not in current
    )
    updated = tuple(
        a
        for a in incoming
        if (a.subdivision_id, a.locale_id, normalize_search(a.alias)) in current
        and current[(a.subdivision_id, a.locale_id, normalize_search(a.alias))] != a
    )
    return new, updated


def _is_trimmed(text: str) -> bool:
    return bool(text) and text == text.strip()


def _successors(value: object) -> tuple[str, ...]:
    items = value if isinstance(value, list) else []
    return tuple(sorted(item if isinstance(item, str) else "" for item in items))


def _has_provenance(provenance: Any) -> bool:
    if not isinstance(provenance, Mapping):
        return False
    source = provenance.get("source")
    return isinstance(source, str) and bool(source.strip())


def _code(value: object) -> str:
    item = value if isinstance(value, Mapping) else {}
    raw = item.get("iso_code")
    return raw if isinstance(raw, str) else ""


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def _optional(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _integer(value: object) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0
