"""Caso de uso: incorporar un snapshot de Time Zones en una única transacción."""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from gi_common_reference.timezones.domain.catalog import incoming_from, plan_catalog_changes
from gi_common_reference.timezones.domain.errors import ConstraintRejected
from gi_common_reference.timezones.domain.model import Violation
from gi_common_reference.timezones.domain.ports import TimeZoneRepository
from gi_common_reference.timezones.domain.snapshot import evaluate_snapshot

RULE_BY_CONSTRAINT = {
    "timezone_pkey": "RF-3",
    "timezone_iana_name_ci_key": "RF-3",
    "timezone_iana_name_format": "RF-3",
    "timezone_kind_valid": "RF-4",
    "timezone_status_valid": "RF-4",
    "timezone_alias_pkey": "RF-3",
    "timezone_alias_ci_key": "RF-3",
    "timezone_alias_format": "RF-6",
    "timezone_alias_timezone_fk": "RF-6",
    "timezone_canonical_alias_disjoint": "RF-6",
    "timezone_rename_requires_alias": "RF-5",
    "country_timezone_pkey": "RF-7",
    "country_timezone_country_fk": "RF-7",
    "country_timezone_timezone_fk": "RF-7",
    "country_timezone_source_trimmed": "RF-7",
    "timezone_locale_pkey": "RF-8",
    "timezone_locale_locale_fk": "RF-8",
    "timezone_locale_timezone_fk": "RF-8",
    "timezone_locale_label_trimmed": "RF-8",
    "timezone_locale_terms_no_nulls": "RF-8",
    "timezone_locale_source_trimmed": "RF-8",
}


class Outcome(StrEnum):
    INCORPORATED = "incorporated"
    NOOP = "noop"
    REJECTED = "rejected"


@dataclass(frozen=True)
class IncorporationResult:
    outcome: Outcome
    snapshot_version: int
    violations: tuple[Violation, ...] = ()
    new_timezones: int = 0
    updated_timezones: int = 0
    new_aliases: int = 0
    associations: int = 0
    localizations: int = 0
    locale_snapshot_version: int | None = None
    country_snapshot_version: int | None = None
    tzdb_version: str = ""


def incorporate_snapshot(
    document: Mapping[str, Any], repository: TimeZoneRepository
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
            plan = plan_catalog_changes(incoming, tx.current_state(), locales, countries)
            if (
                not plan.ok
                or locales.snapshot_version is None
                or countries.snapshot_version is None
            ):
                return IncorporationResult(Outcome.REJECTED, version, plan.violations)

            tx.insert_snapshot(document, locales.snapshot_version, countries.snapshot_version)
            tx.insert_timezones(plan.new_timezones, version)
            tx.update_timezones(plan.updated_timezones, version)
            tx.insert_aliases(plan.new_aliases, version)
            tx.replace_associations(plan.associations)
            tx.replace_localizations(plan.localizations)
            tx.check_constraints()
    except ConstraintRejected as error:
        rule = RULE_BY_CONSTRAINT.get(error.constraint or "", "RF-10")
        message = f"la base de datos rechazó el estado final del catálogo: {error}"
        return IncorporationResult(Outcome.REJECTED, version, (Violation(rule, message),))
    return IncorporationResult(
        Outcome.INCORPORATED,
        version,
        new_timezones=len(plan.new_timezones),
        updated_timezones=len(plan.updated_timezones),
        new_aliases=len(plan.new_aliases),
        associations=len(plan.associations),
        localizations=len(plan.localizations),
        locale_snapshot_version=locales.snapshot_version,
        country_snapshot_version=countries.snapshot_version,
        tzdb_version=incoming.tzdb.version,
    )
