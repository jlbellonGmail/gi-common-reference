"""Constructores de snapshots de Time Zones para pruebas: sintéticos, NO productivos.

Los nombres IANA son ejemplos reales para probar el contrato; no son el catálogo mundial oficial
ni una importación de tzdb. La procedencia lo declara. El id de país sale del fixture de Countries.
"""

import copy
import hashlib
import json
import uuid
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from gi_common_reference.timezones.domain.digest import content_digest
from tests.fixtures.countries import country_id
from tests.fixtures.regions import EN, ES

NAMESPACE = uuid.UUID("55555555-6666-7777-8888-999999999999")
EXAMPLE = Path(__file__).resolve().parents[2] / "contracts" / "time-zones-snapshot.v1.example.json"


def timezone_id(key: str) -> str:
    return str(uuid.uuid5(NAMESPACE, f"timezone:{key}"))


def alias_hash(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def seal(document: dict[str, Any]) -> dict[str, Any]:
    sealed = copy.deepcopy(document)
    sealed["content_digest"] = content_digest(sealed)
    return sealed


def timezones_default() -> list[dict[str, Any]]:
    return [
        {
            "timezone_id": timezone_id("ba"),
            "iana_name": "America/Argentina/Buenos_Aires",
            "kind": "geographic",
            "status": "active",
        },
        {
            "timezone_id": timezone_id("ny"),
            "iana_name": "America/New_York",
            "kind": "geographic",
            "status": "active",
        },
        {
            "timezone_id": timezone_id("la"),
            "iana_name": "America/Los_Angeles",
            "kind": "geographic",
            "status": "active",
        },
        {
            "timezone_id": timezone_id("tor"),
            "iana_name": "America/Toronto",
            "kind": "geographic",
            "status": "active",
        },
        {
            "timezone_id": timezone_id("kol"),
            "iana_name": "Asia/Kolkata",
            "kind": "geographic",
            "status": "active",
        },
        {
            "timezone_id": timezone_id("utc"),
            "iana_name": "Etc/UTC",
            "kind": "fixed_offset",
            "status": "active",
        },
        {
            "timezone_id": timezone_id("gmt3"),
            "iana_name": "Etc/GMT+3",
            "kind": "fixed_offset",
            "status": "active",
        },
        {
            "timezone_id": timezone_id("troll"),
            "iana_name": "Antarctica/Troll",
            "kind": "geographic",
            "status": "active",
        },
    ]


def aliases_default() -> list[dict[str, Any]]:
    return [
        {"alias": "US/Eastern", "timezone_id": timezone_id("ny")},
        {"alias": "America/Buenos_Aires", "timezone_id": timezone_id("ba")},
        {"alias": "Asia/Calcutta", "timezone_id": timezone_id("kol")},
        {"alias": "GMT", "timezone_id": timezone_id("utc")},
    ]


def associations_default() -> list[dict[str, Any]]:
    return [
        {
            "country_id": country_id("AR"),
            "timezone_id": timezone_id("ba"),
            "source": "zone1970.tab (sintético)",
        },
        {
            "country_id": country_id("US"),
            "timezone_id": timezone_id("ny"),
            "source": "zone1970.tab (sintético)",
        },
        {
            "country_id": country_id("US"),
            "timezone_id": timezone_id("la"),
            "source": "zone1970.tab (sintético)",
        },
        {
            "country_id": country_id("CA"),
            "timezone_id": timezone_id("tor"),
            "source": "zone1970.tab (sintético)",
        },
    ]


def localizations_default() -> list[dict[str, Any]]:
    return [
        {
            "timezone_id": timezone_id("ny"),
            "locale_id": EN,
            "label": "Eastern Time",
            "search_terms": ["New York", "Estados Unidos"],
            "source": "sintético (no CLDR)",
        },
        {
            "timezone_id": timezone_id("ny"),
            "locale_id": ES,
            "label": "Hora del Este",
            "search_terms": ["Nueva York", "Estados Unidos"],
            "source": "sintético (no CLDR)",
        },
        {
            "timezone_id": timezone_id("ba"),
            "locale_id": ES,
            "label": "Hora de Argentina",
            "search_terms": ["Buenos Aires", "Argentina"],
            "source": "sintético (no CLDR)",
        },
    ]


def provenance_default() -> dict[str, Any]:
    files = [
        {"name": "zone1970.tab", "sha256": alias_hash("zone1970.tab sintético")},
        {"name": "zone.tab", "sha256": alias_hash("zone.tab sintético")},
        {"name": "backward", "sha256": alias_hash("backward sintético")},
        {"name": "etcetera", "sha256": alias_hash("etcetera sintético")},
    ]
    return {
        "sources": [
            {
                "role": role,
                "name": f"tzdb sintético ({role})",
                "edition": "2025b",
                "retrieved_at": "2026-12-17",
                "location": "tests/fixtures/timezones.py (no productivo)",
                "checksum": file["sha256"],
                "license": "dominio público (ejemplo sintético)",
            }
            for role, file in zip(
                ("zones", "aliases", "country_associations", "localizations"), files, strict=True
            )
        ],
        "unresolved_conflicts": [],
    }


def tzdb_default() -> dict[str, Any]:
    return {
        "version": "2025b",
        "profile": "tzdb-iana-v1",
        "files": [
            {"name": "zone1970.tab", "sha256": alias_hash("zone1970.tab sintético")},
            {"name": "zone.tab", "sha256": alias_hash("zone.tab sintético")},
            {"name": "backward", "sha256": alias_hash("backward sintético")},
            {"name": "etcetera", "sha256": alias_hash("etcetera sintético")},
        ],
    }


def build_snapshot(
    version: int = 1,
    *,
    timezones: Sequence[dict[str, Any]] | None = None,
    aliases: Sequence[dict[str, Any]] | None = None,
    country_timezones: Sequence[dict[str, Any]] | None = None,
    localizations: Sequence[dict[str, Any]] | None = None,
    tzdb: dict[str, Any] | None = None,
    provenance: dict[str, Any] | None = None,
    locale_snapshot_version: int = 1,
    country_snapshot_version: int = 1,
) -> dict[str, Any]:
    document: dict[str, Any] = {
        "snapshot_version": version,
        "content_digest": "",
        "locale_snapshot_version": locale_snapshot_version,
        "country_snapshot_version": country_snapshot_version,
        "tzdb": tzdb if tzdb is not None else tzdb_default(),
        "provenance": provenance if provenance is not None else provenance_default(),
        "timezones": list(timezones if timezones is not None else timezones_default()),
        "aliases": list(aliases if aliases is not None else aliases_default()),
        "country_timezones": list(
            country_timezones if country_timezones is not None else associations_default()
        ),
        "localizations": list(
            localizations if localizations is not None else localizations_default()
        ),
    }
    return seal(document)


if __name__ == "__main__":
    EXAMPLE.write_text(
        json.dumps(build_snapshot(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
