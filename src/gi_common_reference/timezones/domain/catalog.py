"""Validación del catálogo Time Zones de un snapshot contra el estado vigente.

Función pura: no toca base de datos ni red. Se detiene en el primer paso que falla e informa todas
las violaciones de ese paso. Separación de responsabilidades: la identidad (`timezone_id`) es
estable; el nombre IANA puede cambiar en una versión solo si el nombre anterior queda como alias
del mismo `timezone_id`; el destino de un alias publicado es inmutable.
"""

import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from gi_common_reference.timezones.domain.model import (
    KINDS,
    STATUSES,
    TZDB_PROFILE,
    AliasRecord,
    CatalogState,
    CountryCatalog,
    CountryTimeZoneRecord,
    IncomingCatalog,
    LocaleCatalog,
    LocalizationRecord,
    Provenance,
    ProvenanceSource,
    TimeZoneRecord,
    TzdbFile,
    TzdbInfo,
    Violation,
)

UUID_FORMAT = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
IANA_NAME = re.compile(r"^[A-Za-z0-9_+\-]+(/[A-Za-z0-9_+\-]+)*$")
SHA256 = re.compile(r"^sha256:[0-9a-f]{64}$")
SOURCE_ROLES = ("zones", "aliases", "country_associations", "localizations")


@dataclass(frozen=True)
class CatalogPlan:
    violations: tuple[Violation, ...] = ()
    new_timezones: tuple[TimeZoneRecord, ...] = ()
    updated_timezones: tuple[TimeZoneRecord, ...] = ()
    new_aliases: tuple[AliasRecord, ...] = ()
    associations: tuple[CountryTimeZoneRecord, ...] = ()
    localizations: tuple[LocalizationRecord, ...] = ()

    @property
    def ok(self) -> bool:
        return not self.violations


def incoming_from(document: Mapping[str, Any]) -> IncomingCatalog:
    tzdb = document.get("tzdb", {})
    provenance = document.get("provenance", {})
    sources = provenance.get("sources", []) if isinstance(provenance, Mapping) else []
    return IncomingCatalog(
        snapshot_version=_int(document.get("snapshot_version")),
        tzdb=TzdbInfo(
            version=_text(tzdb.get("version")) if isinstance(tzdb, Mapping) else "",
            profile=_text(tzdb.get("profile")) if isinstance(tzdb, Mapping) else "",
            files=tuple(
                TzdbFile(_text(item.get("name")), _text(item.get("sha256")))
                for item in (tzdb.get("files", []) if isinstance(tzdb, Mapping) else [])
                if isinstance(item, Mapping)
            ),
        ),
        provenance=Provenance(
            sources=tuple(
                ProvenanceSource(
                    role=_text(item.get("role")),
                    name=_text(item.get("name")),
                    edition=_text(item.get("edition")),
                    retrieved_at=_text(item.get("retrieved_at")),
                    location=_text(item.get("location")),
                    checksum=_text(item.get("checksum")),
                    license=_text(item.get("license")),
                )
                for item in sources
                if isinstance(item, Mapping)
            ),
            unresolved_conflicts=tuple(
                provenance.get("unresolved_conflicts", [])
                if isinstance(provenance, Mapping)
                else []
            ),
        ),
        locale_snapshot_version=_int(document.get("locale_snapshot_version")),
        country_snapshot_version=_int(document.get("country_snapshot_version")),
        timezones=tuple(
            TimeZoneRecord(
                _text(item.get("timezone_id")),
                _text(item.get("iana_name")),
                _text(item.get("kind")),
                _text(item.get("status")),
            )
            for item in document.get("timezones", [])
            if isinstance(item, Mapping)
        ),
        aliases=tuple(
            AliasRecord(_text(item.get("alias")), _text(item.get("timezone_id")))
            for item in document.get("aliases", [])
            if isinstance(item, Mapping)
        ),
        associations=tuple(
            CountryTimeZoneRecord(
                _text(item.get("country_id")),
                _text(item.get("timezone_id")),
                _text(item.get("source")),
            )
            for item in document.get("country_timezones", [])
            if isinstance(item, Mapping)
        ),
        localizations=tuple(
            LocalizationRecord(
                _text(item.get("timezone_id")),
                _text(item.get("locale_id")),
                _text(item.get("label")),
                tuple(str(term) for term in item.get("search_terms", [])),
                _text(item.get("source")),
            )
            for item in document.get("localizations", [])
            if isinstance(item, Mapping)
        ),
    )


def plan_catalog_changes(
    incoming: IncomingCatalog,
    current: CatalogState,
    locales: LocaleCatalog,
    countries: CountryCatalog,
) -> CatalogPlan:
    checks = (
        _check_metadata,
        _check_dependency_versions,
        _check_identities,
        _check_aliases,
        _check_associations,
        _check_localizations,
    )
    for check in checks:
        violations = check(incoming, current, locales, countries)
        if violations:
            return CatalogPlan(violations=tuple(violations))

    published = {record.timezone_id: record for record in current.timezones}
    new = tuple(r for r in incoming.timezones if r.timezone_id not in published)
    updated = tuple(
        r
        for r in incoming.timezones
        if r.timezone_id in published
        and _identity_metadata(r) != _identity_metadata(published[r.timezone_id])
    )
    known_aliases = {(a.alias.lower(), a.timezone_id) for a in current.aliases}
    new_aliases = tuple(
        a for a in incoming.aliases if (a.alias.lower(), a.timezone_id) not in known_aliases
    )
    return CatalogPlan(
        new_timezones=new,
        updated_timezones=updated,
        new_aliases=new_aliases,
        associations=incoming.associations,
        localizations=incoming.localizations,
    )


def _check_metadata(
    incoming: IncomingCatalog,
    current: CatalogState,
    locales: LocaleCatalog,
    countries: CountryCatalog,
) -> list[Violation]:
    violations: list[Violation] = []
    tzdb = incoming.tzdb
    if not tzdb.version or not tzdb.profile or not tzdb.files:
        violations.append(
            Violation("RF-9", "tzdb debe declarar version, profile y al menos un archivo")
        )
    if tzdb.profile and tzdb.profile != TZDB_PROFILE:
        violations.append(
            Violation(
                "RF-9",
                f"tzdb.profile {tzdb.profile!r} no está soportado: se exige {TZDB_PROFILE!r}",
            )
        )
    names = Counter(file.name for file in tzdb.files)
    for file in tzdb.files:
        if not file.name or not SHA256.fullmatch(file.sha256):
            violations.append(Violation("RF-9", f"archivo tzdb {file.name!r} sin sha256 válido"))
    for name, count in names.items():
        if count > 1:
            violations.append(Violation("RF-9", f"archivo tzdb repetido: {name!r}"))

    roles = Counter(source.role for source in incoming.provenance.sources)
    required = ["zones", "aliases"]
    if incoming.associations:
        required.append("country_associations")
    if incoming.localizations:
        required.append("localizations")
    for role in required:
        if roles[role] == 0:
            violations.append(Violation("RF-9", f"falta la fuente de procedencia con rol {role}"))
    for source in incoming.provenance.sources:
        if source.role not in SOURCE_ROLES:
            violations.append(Violation("RF-9", f"rol de procedencia desconocido: {source.role!r}"))
        fields = (
            source.name,
            source.edition,
            source.retrieved_at,
            source.location,
            source.checksum,
            source.license,
        )
        if not all(field.strip() for field in fields):
            violations.append(
                Violation("RF-9", f"la fuente {source.role!r} tiene campos obligatorios vacíos")
            )
    if incoming.provenance.unresolved_conflicts:
        violations.append(
            Violation("RF-9", "hay conflictos de fuente sin resolver en la procedencia")
        )
    return violations


def _check_dependency_versions(
    incoming: IncomingCatalog,
    current: CatalogState,
    locales: LocaleCatalog,
    countries: CountryCatalog,
) -> list[Violation]:
    violations: list[Violation] = []
    if locales.snapshot_version is None:
        violations.append(Violation("RF-9", "no hay una versión vigente del catálogo Locale"))
    elif (
        incoming.locale_snapshot_version < 1
        or incoming.locale_snapshot_version > locales.snapshot_version
    ):
        violations.append(
            Violation(
                "RF-9",
                f"locale_snapshot_version {incoming.locale_snapshot_version} no es válida "
                f"(vigente {locales.snapshot_version})",
            )
        )
    if countries.snapshot_version is None:
        violations.append(Violation("RF-9", "no hay una versión vigente del catálogo Countries"))
    elif (
        incoming.country_snapshot_version < 1
        or incoming.country_snapshot_version > countries.snapshot_version
    ):
        violations.append(
            Violation(
                "RF-9",
                f"country_snapshot_version {incoming.country_snapshot_version} no es válida "
                f"(vigente {countries.snapshot_version})",
            )
        )
    return violations


def _check_identities(
    incoming: IncomingCatalog,
    current: CatalogState,
    locales: LocaleCatalog,
    countries: CountryCatalog,
) -> list[Violation]:
    violations: list[Violation] = []
    by_id = {record.timezone_id: record for record in current.timezones}
    incoming_ids = Counter(record.timezone_id for record in incoming.timezones)
    incoming_names = Counter(record.iana_name.lower() for record in incoming.timezones)

    for record in current.timezones:
        if record.timezone_id not in incoming_ids:
            violations.append(
                Violation(
                    "RF-5", f"falta la zona publicada {record.iana_name} ({record.timezone_id})"
                )
            )
    for record in incoming.timezones:
        if not UUID_FORMAT.fullmatch(record.timezone_id):
            violations.append(Violation("RF-2", f"{record.iana_name!r}: timezone_id no es un UUID"))
        if not IANA_NAME.fullmatch(record.iana_name):
            violations.append(Violation("RF-3", f"nombre IANA inválido: {record.iana_name!r}"))
        if record.kind not in KINDS:
            violations.append(
                Violation("RF-4", f"{record.iana_name}: kind inválido {record.kind!r}")
            )
        if record.status not in STATUSES:
            violations.append(
                Violation("RF-4", f"{record.iana_name}: status inválido {record.status!r}")
            )
        published = by_id.get(record.timezone_id)
        if published is not None:
            if record.kind != published.kind:
                violations.append(
                    Violation(
                        "RF-4",
                        f"{record.timezone_id}: kind publicado inmutable "
                        f"({published.kind} -> {record.kind})",
                    )
                )
            if record.iana_name != published.iana_name:
                # Escritura exacta (RF-5, RF-14): el alias publicado ya no puede cambiarla.
                old_as_alias = any(
                    alias.alias == published.iana_name and alias.timezone_id == record.timezone_id
                    for alias in incoming.aliases
                )
                if not old_as_alias:
                    violations.append(
                        Violation(
                            "RF-5",
                            f"{record.timezone_id}: cambia el nombre IANA de "
                            f"{published.iana_name} a {record.iana_name} sin conservar el anterior "
                            "como alias, con la misma escritura, del mismo timezone_id",
                        )
                    )
        elif record.iana_name.lower() in {alias.alias.lower() for alias in current.aliases}:
            violations.append(
                Violation(
                    "RF-3",
                    f"el nombre IANA {record.iana_name!r} ya fue un alias publicado",
                )
            )

    for timezone_id, count in incoming_ids.items():
        if count > 1:
            violations.append(
                Violation("RF-3", f"el timezone_id {timezone_id!r} está repetido en el snapshot")
            )
    for name, count in incoming_names.items():
        if count > 1:
            violations.append(Violation("RF-3", f"el nombre IANA {name!r} está repetido"))
    return violations


def _check_aliases(
    incoming: IncomingCatalog,
    current: CatalogState,
    locales: LocaleCatalog,
    countries: CountryCatalog,
) -> list[Violation]:
    violations: list[Violation] = []
    timezones = {record.timezone_id: record for record in incoming.timezones}
    canonical = {record.iana_name.lower(): record.timezone_id for record in incoming.timezones}
    incoming_by_key = {alias.alias.lower(): alias for alias in incoming.aliases}
    counts = Counter(alias.alias.lower() for alias in incoming.aliases)

    for alias in current.aliases:
        found = incoming_by_key.get(alias.alias.lower())
        if found is None:
            violations.append(Violation("RF-5", f"falta el alias publicado {alias.alias!r}"))
        elif found.alias != alias.alias:
            violations.append(
                Violation(
                    "RF-5",
                    f"el alias publicado {alias.alias!r} cambia su escritura a {found.alias!r}",
                )
            )
        elif found.timezone_id != alias.timezone_id:
            violations.append(
                Violation(
                    "RF-5",
                    f"el alias {alias.alias!r} cambia de destino publicado "
                    f"({alias.timezone_id} -> {found.timezone_id})",
                )
            )
    for alias in incoming.aliases:
        if not IANA_NAME.fullmatch(alias.alias):
            violations.append(Violation("RF-6", f"alias inválido: {alias.alias!r}"))
        if alias.alias.lower() in canonical:
            violations.append(
                Violation(
                    "RF-6",
                    f"el alias {alias.alias!r} coincide con el nombre IANA canónico "
                    f"{canonical[alias.alias.lower()]!r}",
                )
            )
        target = timezones.get(alias.timezone_id)
        if target is None:
            violations.append(
                Violation(
                    "RF-6",
                    f"el alias {alias.alias!r} apunta a un timezone_id inexistente en el snapshot",
                )
            )
        elif alias.alias.lower() == target.iana_name.lower():
            violations.append(
                Violation(
                    "RF-6", f"el alias {alias.alias!r} apunta a sí mismo ({target.iana_name})"
                )
            )
    for key, count in counts.items():
        if count > 1:
            violations.append(Violation("RF-3", f"el alias {key!r} está repetido"))
    return violations


def _check_associations(
    incoming: IncomingCatalog,
    current: CatalogState,
    locales: LocaleCatalog,
    countries: CountryCatalog,
) -> list[Violation]:
    violations: list[Violation] = []
    timezones = {record.timezone_id for record in incoming.timezones}
    country_status = {country.country_id: country.status for country in countries.countries}
    current_pairs = {(item.country_id, item.timezone_id) for item in current.associations}
    seen = Counter((item.country_id, item.timezone_id) for item in incoming.associations)

    for item in incoming.associations:
        if not UUID_FORMAT.fullmatch(item.country_id):
            violations.append(Violation("RF-7", f"country_id no es un UUID: {item.country_id!r}"))
        elif item.country_id not in country_status:
            violations.append(
                Violation(
                    "RF-7",
                    f"el país {item.country_id} no existe en el catálogo Countries",
                )
            )
        elif (
            country_status[item.country_id] != "active"
            and (item.country_id, item.timezone_id) not in current_pairs
        ):
            violations.append(
                Violation(
                    "RF-7",
                    f"el país {item.country_id} está inactive y no puede recibir una "
                    f"asociación país-zona nueva (zona {item.timezone_id})",
                )
            )
        if item.timezone_id not in timezones:
            violations.append(
                Violation(
                    "RF-7",
                    f"la asociación país-zona apunta a timezone_id inexistente {item.timezone_id}",
                )
            )
        if not item.source.strip() or item.source != item.source.strip():
            violations.append(
                Violation(
                    "RF-7",
                    f"{item.timezone_id}: la procedencia de la asociación país-zona está vacía "
                    "o tiene espacios en los bordes",
                )
            )
    for (country_id, timezone_id), count in seen.items():
        if count > 1:
            violations.append(
                Violation(
                    "RF-7",
                    f"asociación país-zona repetida: {country_id}/{timezone_id}",
                )
            )
    return violations


def _check_localizations(
    incoming: IncomingCatalog,
    current: CatalogState,
    locales: LocaleCatalog,
    countries: CountryCatalog,
) -> list[Violation]:
    violations: list[Violation] = []
    timezones = {record.timezone_id for record in incoming.timezones}
    locale_by_id = {locale.locale_id: locale for locale in locales.locales}
    current_pairs = {(item.timezone_id, item.locale_id) for item in current.localizations}
    seen = Counter((item.timezone_id, item.locale_id) for item in incoming.localizations)

    for item in incoming.localizations:
        if item.timezone_id not in timezones:
            violations.append(
                Violation(
                    "RF-8",
                    f"localización apunta a timezone_id inexistente {item.timezone_id}",
                )
            )
        locale = locale_by_id.get(item.locale_id)
        if locale is None:
            violations.append(
                Violation(
                    "RF-8",
                    f"el locale_id {item.locale_id} no existe en el catálogo Locale",
                )
            )
        elif locale.status != "active" and (item.timezone_id, item.locale_id) not in current_pairs:
            violations.append(
                Violation(
                    "RF-8",
                    f"el locale {locale.code} está inactive y no puede recibir "
                    "una localización nueva",
                )
            )
        if not item.label.strip() or item.label != item.label.strip():
            violations.append(
                Violation("RF-8", f"{item.timezone_id}: label vacío o con espacios en los bordes")
            )
        if not item.source.strip() or item.source != item.source.strip():
            violations.append(
                Violation(
                    "RF-8",
                    f"{item.timezone_id}: fuente de la localización vacía o con espacios en los "
                    "bordes",
                )
            )
        terms = Counter(item.search_terms)
        for term in item.search_terms:
            if not term.strip() or term != term.strip():
                violations.append(
                    Violation("RF-8", f"{item.timezone_id}: término de búsqueda vacío o con bordes")
                )
        for term, count in terms.items():
            if count > 1:
                violations.append(
                    Violation("RF-8", f"{item.timezone_id}: término de búsqueda repetido {term!r}")
                )
    for (timezone_id, locale_id), count in seen.items():
        if count > 1:
            violations.append(
                Violation(
                    "RF-8",
                    f"localización repetida para {timezone_id}/{locale_id}",
                )
            )
    return violations


def _identity_metadata(record: TimeZoneRecord) -> tuple[str, str, str]:
    return record.iana_name, record.kind, record.status


def _int(value: object) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""
