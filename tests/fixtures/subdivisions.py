"""Constructores de snapshots sintéticos de Administrative Subdivisions (NO productivos).

Los datos son fixtures deterministas para pruebas y aceptación local. Los nombres y códigos
se inspiran en ejemplos ISO 3166-2, pero el conjunto es sintético y no constituye cobertura
mundial ni aceptación de producción. Los ids de subdivisiones derivan de una clave lógica
estable independiente del código para ejercitar recodificaciones.
"""

import copy
import uuid
from collections.abc import Sequence
from typing import Any

from gi_common_reference.subdivisions.domain.digest import content_digest
from gi_common_reference.subdivisions.domain.policy import (
    CountrySelectionProfile,
    RequiredLocale,
    RequiredLocales,
    SelectionProfile,
)
from tests.fixtures import countries as countries_fx
from tests.fixtures.regions import EN as EN
from tests.fixtures.regions import ES as ES

NAMESPACE = uuid.UUID("44444444-5555-6666-7777-888888888888")
POLICY = RequiredLocales(1, (RequiredLocale(EN, "en"), RequiredLocale(ES, "es")))
PROFILE = SelectionProfile(
    1,
    frozenset(
        {
            "province",
            "state",
            "canton",
            "administrative_region",
            "federal_district",
            "territory",
            "autonomous_city",
            "autonomous_region",
            "region",
            "special_municipality",
            "prefecture",
        }
    ),
    frozenset(
        {
            "department",
            "municipality",
            "locality",
            "commune",
            "district",
            "parish",
            "borough",
            "county",
        }
    ),
    (
        CountrySelectionProfile(
            "AR",
            frozenset({"province", "autonomous_city"}),
            frozenset({"department", "municipality", "locality"}),
        ),
        CountrySelectionProfile(
            "US",
            frozenset({"state", "federal_district", "territory"}),
            frozenset({"county", "municipality", "locality"}),
        ),
        CountrySelectionProfile(
            "CA",
            frozenset({"province", "territory"}),
            frozenset({"county", "municipality", "locality"}),
        ),
        CountrySelectionProfile(
            "TW",
            frozenset({"special_municipality", "province"}),
            frozenset({"district", "municipality", "locality"}),
        ),
        CountrySelectionProfile(
            "NA", frozenset({"region"}), frozenset({"constituency", "municipality", "locality"})
        ),
        CountrySelectionProfile(
            "PR", frozenset({"territory"}), frozenset({"municipality", "locality"})
        ),
    ),
)

# clave lógica → (iso_code, país alpha2, categoría, nombre en, nombre es, alias)
ENTRIES: dict[str, tuple[str, str, str, str, str, tuple[str, ...]]] = {
    "ar-b": ("AR-B", "AR", "province", "Buenos Aires", "Buenos Aires", ("PBA",)),
    "ar-c": ("AR-C", "AR", "province", "Córdoba", "Córdoba", ()),
    "ar-sf": ("AR-SF", "AR", "province", "Santa Fe", "Santa Fe", ()),
    "ar-j": ("AR-J", "AR", "province", "San Juan", "San Juan", ()),
    "us-ca": ("US-CA", "US", "state", "California", "California", ("Calif.",)),
    "us-ny": ("US-NY", "US", "state", "New York", "Nueva York", ()),
    "us-wa": ("US-WA", "US", "state", "Washington", "Washington", ()),
    "us-tx": ("US-TX", "US", "state", "Texas", "Texas", ()),
    "ca-on": ("CA-ON", "CA", "province", "Ontario", "Ontario", ()),
    "ca-qc": ("CA-QC", "CA", "province", "Quebec", "Quebec", ()),
    "ca-yt": ("CA-YT", "CA", "territory", "Yukon", "Yukón", ()),
    "tw-tpe": ("TW-TPE", "TW", "special_municipality", "Taipei", "Taipéi", ()),
    "na-kh": ("NA-KH", "NA", "region", "Khomas", "Khomas", ()),
    "ca-sj": ("CA-SJ", "CA", "province", "San Juan", "San Juan", ()),
    "us-dc": (
        "US-DC",
        "US",
        "federal_district",
        "District of Columbia",
        "Distrito de Columbia",
        (),
    ),
}

DEFAULT_KEYS = (
    "ar-b",
    "ar-c",
    "ar-sf",
    "ar-j",
    "us-ca",
    "us-ny",
    "us-wa",
    "us-tx",
    "ca-on",
    "ca-qc",
    "ca-yt",
    "ca-sj",
    "tw-tpe",
    "na-kh",
)


def subdivision_id(key: str) -> str:
    return str(uuid.uuid5(NAMESPACE, f"subdivision:{key}"))


def subdivision(key: str, /, **overrides: Any) -> dict[str, Any]:
    iso_code, alpha2, category, *_ = ENTRIES[key]
    base: dict[str, Any] = {
        "subdivision_id": subdivision_id(key),
        "country_id": countries_fx.country_id(alpha2),
        "iso_code": iso_code,
        "category": category,
        "status": "active",
        "valid_from": "2026-01-01",
        "valid_to": None,
        "successor_subdivision_ids": [],
    }
    return {**base, **overrides}


def names_for(key: str) -> list[dict[str, Any]]:
    _, _, _, name_en, name_es, _ = ENTRIES[key]
    sid = subdivision_id(key)
    return [
        {"subdivision_id": sid, "locale_id": EN, "name": name_en},
        {"subdivision_id": sid, "locale_id": ES, "name": name_es},
    ]


def aliases_for(key: str) -> list[dict[str, Any]]:
    *_, aliases = ENTRIES[key]
    sid = subdivision_id(key)
    return [
        {"subdivision_id": sid, "locale_id": EN, "alias": alias, "alias_locale_id": ES}
        for alias in aliases
    ]


def alias_items(keys: Sequence[str]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for key in keys:
        *_, aliases = ENTRIES[key]
        for alias in aliases:
            items.append({"subdivision_id": subdivision_id(key), "locale_id": EN, "alias": alias})
    return items


def provenance(**overrides: Any) -> dict[str, Any]:
    def source(role: str, name: str) -> dict[str, Any]:
        return {
            "role": role,
            "name": name,
            "edition": "synthetic-1",
            "retrieved_at": "2026-12-17",
            "location": "tests/fixtures (sintético, no productivo)",
            "checksum": "sha256:" + "0" * 64,
            "license": "CC0-1.0 (fixture sintético)",
        }

    base: dict[str, Any] = {
        "sources": [
            source("identity", "ISO 3166-2 (sintético)"),
            source("names", "CLDR (sintético)"),
            source("aliases", "Alias verificados sintéticos"),
            source("coverage", "Perfil de selección sintético"),
        ],
        "unresolved_conflicts": [],
    }
    return {**base, **overrides}


def recoding_provenance(reference: str = "ISO 3166-2 newsletter") -> dict[str, Any]:
    return {"source": "ISO 3166 Maintenance Agency (sintético)", "reference": reference}


def coverage(
    *,
    pending: Sequence[str] = ("PR",),
    complete: Sequence[str] = ("AR", "US", "CA", "TW", "NA"),
    not_applicable: Sequence[str] = ("AQ", "BV"),
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for key in complete:
        rows.append(
            {
                "country_id": countries_fx.country_id(key),
                "status": "complete",
                "justification": "Cobertura sintética completa para el perfil v1",
            }
        )
    for key in pending:
        rows.append(
            {
                "country_id": countries_fx.country_id(key),
                "status": "pending",
                "justification": "Dataset mundial pendiente de la etapa PREP",
            }
        )
    for key in not_applicable:
        rows.append(
            {
                "country_id": countries_fx.country_id(key),
                "status": "not_applicable",
                "justification": "Sin subdivisiones elegibles bajo el perfil v1",
            }
        )
    return rows


def seal(document: dict[str, Any]) -> dict[str, Any]:
    sealed = copy.deepcopy(document)
    sealed["content_digest"] = content_digest(sealed)
    return sealed


def build_snapshot(
    version: int = 1,
    *,
    keys: Sequence[str] = DEFAULT_KEYS,
    subdivisions: Sequence[dict[str, Any]] | None = None,
    subdivision_names: Sequence[dict[str, Any]] | None = None,
    subdivision_aliases: Sequence[dict[str, Any]] | None = None,
    coverage_rows: Sequence[dict[str, Any]] | None = None,
    recodings: Sequence[dict[str, Any]] = (),
    code_reassignments: Sequence[dict[str, Any]] = (),
    country_snapshot_version: int = 1,
    selection_profile_version: int = 1,
    catalog_provenance: dict[str, Any] | None = None,
) -> dict[str, Any]:
    subdivision_list = (
        list(subdivisions) if subdivisions is not None else [subdivision(key) for key in keys]
    )
    document: dict[str, Any] = {
        "snapshot_version": version,
        "content_digest": "",
        "country_snapshot_version": country_snapshot_version,
        "selection_profile_version": selection_profile_version,
        "provenance": catalog_provenance if catalog_provenance is not None else provenance(),
        "subdivisions": subdivision_list,
        "subdivision_names": (
            list(subdivision_names)
            if subdivision_names is not None
            else [item for key in keys for item in names_for(key)]
        ),
        "subdivision_aliases": (
            list(subdivision_aliases) if subdivision_aliases is not None else alias_items(keys)
        ),
        "coverage": list(coverage_rows) if coverage_rows is not None else coverage(),
        "recodings": list(recodings),
        "code_reassignments": list(code_reassignments),
    }
    return seal(document)


def snapshot_v1() -> dict[str, Any]:
    return build_snapshot(1)


def snapshot_v2() -> dict[str, Any]:
    """v2: retira AR-J con sucesor AR-SF, alta US-DC, alias nuevo y renombre de AR-C en es."""
    keys = (*DEFAULT_KEYS, "us-dc")
    subdivisions = [
        subdivision(
            key,
            status="inactive",
            valid_from="2020-01-01",
            valid_to="2026-01-01",
            successor_subdivision_ids=[subdivision_id("ar-sf")],
        )
        if key == "ar-j"
        else subdivision(key)
        for key in keys
    ]
    names: list[dict[str, Any]] = []
    for key in keys:
        rows = names_for(key)
        if key == "ar-c":
            rows[1]["name"] = "Córdoba (provincia)"
        names += rows
    aliases = alias_items(keys) + [
        {"subdivision_id": subdivision_id("ar-c"), "locale_id": ES, "alias": "Córdoba Capital"}
    ]
    return build_snapshot(
        2,
        keys=keys,
        subdivisions=subdivisions,
        subdivision_names=names,
        subdivision_aliases=aliases,
    )


def full_name(locale_id: str, name: str, key: str | None = None) -> dict[str, Any]:
    return {
        "subdivision_id": subdivision_id(key or "ar-b"),
        "locale_id": locale_id,
        "name": name,
    }
