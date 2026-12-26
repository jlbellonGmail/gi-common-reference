"""Validación pura del catálogo Time Zones y clasificación A/B/C/D."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, cast

import pytest

from gi_common_reference.timezones.application.incorporate import (
    RULE_BY_CONSTRAINT,
    Outcome,
    incorporate_snapshot,
)
from gi_common_reference.timezones.domain.catalog import incoming_from, plan_catalog_changes
from gi_common_reference.timezones.domain.errors import ConstraintRejected
from gi_common_reference.timezones.domain.model import (
    CatalogState,
    CountryCatalog,
    CountryInfo,
    LocaleCatalog,
    LocaleInfo,
)
from gi_common_reference.timezones.domain.ports import TimeZoneRepository
from gi_common_reference.timezones.domain.snapshot import (
    Classification,
    HistoricalSnapshot,
    evaluate_snapshot,
)
from tests.fixtures.countries import country_id
from tests.fixtures.regions import EN, ES
from tests.fixtures.timezones import (
    aliases_default,
    associations_default,
    build_snapshot,
    localizations_default,
    seal,
    timezone_id,
    timezones_default,
    tzdb_default,
)


def locales(*, es_status: str = "active", fr: bool = True) -> LocaleCatalog:
    items = [LocaleInfo(EN, "en", "active"), LocaleInfo(ES, "es", es_status)]
    if fr:
        items.append(LocaleInfo("b8756f67-cbc0-4499-b3b6-453605c505b2", "fr", "active"))
    return LocaleCatalog(1, tuple(items))


def countries(*keys: str) -> CountryCatalog:
    selected = keys or ("AR", "US", "CA")
    return CountryCatalog(1, tuple(CountryInfo(country_id(k), "active") for k in selected))


def countries_with_inactive(*inactive: str) -> CountryCatalog:
    return CountryCatalog(
        1,
        tuple(
            CountryInfo(country_id(k), "inactive" if k in inactive else "active")
            for k in ("AR", "US", "CA")
        ),
    )


def state_of(document: dict[str, Any]) -> CatalogState:
    incoming = incoming_from(document)
    return CatalogState(
        incoming.timezones, incoming.aliases, incoming.associations, incoming.localizations
    )


def plan(
    document: dict[str, Any],
    *,
    current: CatalogState | None = None,
    locale_catalog: LocaleCatalog | None = None,
    country_catalog: CountryCatalog | None = None,
) -> Any:
    return plan_catalog_changes(
        incoming_from(document),
        current or CatalogState(),
        locale_catalog or locales(),
        country_catalog or countries(),
    )


def rules(result: Any) -> set[str]:
    return {v.rule for v in result.violations}


def test_constraint_names_map_to_existing_rules() -> None:
    assert RULE_BY_CONSTRAINT["timezone_alias_pkey"] == "RF-3"
    assert RULE_BY_CONSTRAINT["timezone_canonical_alias_disjoint"] == "RF-6"
    assert RULE_BY_CONSTRAINT["timezone_rename_requires_alias"] == "RF-5"
    assert RULE_BY_CONSTRAINT["timezone_iana_name_ci_key"] == "RF-3"
    assert "timezone_alias_alias_key" not in RULE_BY_CONSTRAINT
    assert set(RULE_BY_CONSTRAINT.values()) <= {f"RF-{n}" for n in range(1, 24)}


def test_a_valid_snapshot_has_no_violations_and_plans_new_entities() -> None:
    document = build_snapshot()
    result = plan(document)
    assert result.ok, result.violations
    assert len(result.new_timezones) == len(timezones_default())
    assert len(result.new_aliases) == len(aliases_default())
    assert len(result.associations) == len(associations_default())
    assert len(result.localizations) == len(localizations_default())


def test_digest_and_classification_abcd() -> None:
    document = build_snapshot()
    assert evaluate_snapshot(document, []).classification is Classification.D
    history = [HistoricalSnapshot(1, document["content_digest"])]
    assert evaluate_snapshot(document, history).is_noop
    same_version_other = seal(
        {**document, "content_digest": "", "tzdb": {**document["tzdb"], "version": "2025c"}}
    )
    assert evaluate_snapshot(same_version_other, history).classification is Classification.B
    older = build_snapshot(0)
    older["snapshot_version"] = 0
    assert (
        evaluate_snapshot(older, [HistoricalSnapshot(2, "sha256:" + "a" * 64)]).classification
        is Classification.C
    )
    tampered = {**document, "content_digest": "sha256:" + "0" * 64}
    decision = evaluate_snapshot(tampered, [])
    assert decision.classification is None and decision.rejected


def test_duplicate_zone_id_name_and_alias_are_rejected() -> None:
    rows = timezones_default()
    rows.append({**rows[0]})
    result = plan(build_snapshot(timezones=rows))
    assert "RF-3" in rules(result) and "RF-2" not in rules(result)
    rows = timezones_default()
    rows[1]["iana_name"] = rows[0]["iana_name"]
    assert "RF-3" in rules(plan(build_snapshot(timezones=rows)))
    aliases = aliases_default()
    aliases.append({**aliases[0]})
    assert "RF-3" in rules(plan(build_snapshot(aliases=aliases)))


def test_alias_cannot_collide_with_canonical_or_be_a_self_chain() -> None:
    aliases = [*aliases_default(), {"alias": "America/New_York", "timezone_id": timezone_id("ny")}]
    assert "RF-6" in rules(plan(build_snapshot(aliases=aliases)))
    aliases = [*aliases_default(), {"alias": "Bad/Target", "timezone_id": timezone_id("nope")}]
    assert "RF-6" in rules(plan(build_snapshot(aliases=aliases)))


def test_completeness_and_alias_destination_are_preserved() -> None:
    v1 = build_snapshot()
    current = state_of(v1)
    missing_zone = build_snapshot(timezones=timezones_default()[:-1])
    assert "RF-5" in rules(plan(missing_zone, current=current))
    retargeted = [
        {**a, "timezone_id": timezone_id("la")} if a["alias"] == "US/Eastern" else a
        for a in aliases_default()
    ]
    assert "RF-5" in rules(plan(build_snapshot(aliases=retargeted), current=current))
    missing_alias = build_snapshot(aliases=aliases_default()[:-1])
    assert "RF-5" in rules(plan(missing_alias, current=current))


def test_rename_requires_the_old_name_as_alias_of_the_same_identity() -> None:
    v1 = build_snapshot()
    current = state_of(v1)
    renamed_zones = timezones_default()
    renamed_zones[2]["iana_name"] = "America/Los_Angeles_Nueva"
    without_alias = build_snapshot(timezones=renamed_zones)
    assert "RF-5" in rules(plan(without_alias, current=current))
    with_alias = (
        *aliases_default(),
        {
            "alias": "America/Los_Angeles",
            "timezone_id": timezone_id("la"),
        },
    )
    renamed = build_snapshot(timezones=renamed_zones, aliases=with_alias)
    result = plan(renamed, current=current)
    assert result.ok, result.violations
    assert [r.timezone_id for r in result.updated_timezones] == [timezone_id("la")]
    assert any(a.alias == "America/Los_Angeles" for a in result.new_aliases)


def test_rename_backup_alias_must_keep_the_exact_spelling_of_the_old_name() -> None:
    current = state_of(build_snapshot())
    zones = timezones_default()
    zones[2]["iana_name"] = "America/Los_Angeles_Nueva"
    lowered = [
        *aliases_default(),
        {"alias": "america/los_angeles", "timezone_id": timezone_id("la")},
    ]
    result = plan(build_snapshot(timezones=zones, aliases=lowered), current=current)
    assert rules(result) == {"RF-5"}


def test_status_change_is_an_update_and_kind_is_immutable() -> None:
    v1 = build_snapshot()
    current = state_of(v1)
    zones = timezones_default()
    zones[0]["status"] = "inactive"
    result = plan(build_snapshot(timezones=zones), current=current)
    assert result.ok and result.updated_timezones[0].status == "inactive"
    zones[0]["kind"] = "fixed_offset"
    assert "RF-4" in rules(plan(build_snapshot(timezones=zones), current=current))


@pytest.mark.parametrize("source", [" zone1970.tab", "zone1970.tab ", "zone1970.tab\t"])
def test_a_source_with_surrounding_whitespace_is_rejected(source: str) -> None:
    associations = associations_default()
    associations[0]["source"] = source
    assert rules(plan(build_snapshot(country_timezones=associations))) == {"RF-7"}
    localizations = localizations_default()
    localizations[0]["source"] = source
    assert rules(plan(build_snapshot(localizations=localizations))) == {"RF-8"}


def test_country_associations_validated_and_zone_without_country_allowed() -> None:
    associations = associations_default()
    associations.append({**associations[0]})
    assert "RF-7" in rules(plan(build_snapshot(country_timezones=associations)))
    bad_source = [*associations_default()]
    bad_source[0]["source"] = "  "
    assert "RF-7" in rules(plan(build_snapshot(country_timezones=bad_source)))
    ghost_country = [
        *associations_default(),
        {
            "country_id": "00000000-0000-4000-8000-000000000000",
            "timezone_id": timezone_id("kol"),
            "source": "zone1970.tab",
        },
    ]
    assert "RF-7" in rules(plan(build_snapshot(country_timezones=ghost_country)))
    # una zona sin país y un país con varias zonas son válidos
    document = build_snapshot()
    assert localizations_default()[0]["timezone_id"] == timezone_id("ny")
    assert plan(document).ok


def test_localizations_are_optional_and_validated_against_locale_catalog() -> None:
    without = build_snapshot(localizations=[])
    provenance = {
        **without["provenance"],
        "sources": [s for s in without["provenance"]["sources"] if s["role"] != "localizations"],
    }
    result = plan(build_snapshot(localizations=[], provenance=provenance))
    assert result.ok
    ghost_locale = [
        *localizations_default(),
        {
            "timezone_id": timezone_id("ba"),
            "locale_id": "00000000-0000-4000-8000-000000000000",
            "label": "x",
            "search_terms": [],
            "source": "sintético",
        },
    ]
    assert "RF-8" in rules(plan(build_snapshot(localizations=ghost_locale)))
    inactive_new = [
        *localizations_default(),
        {
            "timezone_id": timezone_id("ba"),
            "locale_id": EN,
            "label": "x",
            "search_terms": [],
            "source": "sintético",
        },
    ]
    assert "RF-8" in rules(
        plan(
            build_snapshot(localizations=inactive_new), locale_catalog=locales(es_status="inactive")
        )
    )
    bad_terms = [*localizations_default()]
    bad_terms[0]["search_terms"] = ["x", "x"]
    assert "RF-8" in rules(plan(build_snapshot(localizations=bad_terms)))


def test_tzdb_and_provenance_metadata_are_required() -> None:
    document = build_snapshot()
    bad_tzdb = {**document, "tzdb": {**document["tzdb"], "version": ""}}
    assert "RF-9" in rules(plan(seal(bad_tzdb)))
    bad_prov = {**document, "provenance": {**document["provenance"], "sources": []}}
    assert "RF-9" in rules(plan(seal(bad_prov)))
    conflict = {**document, "provenance": {**document["provenance"], "unresolved_conflicts": ["x"]}}
    assert "RF-9" in rules(plan(seal(conflict)))


def test_missing_dependency_snapshots_or_future_versions_are_rejected() -> None:
    document = build_snapshot(country_snapshot_version=2)
    result = plan(document, country_catalog=countries())
    assert rules(result) == {"RF-9"}
    result = plan(build_snapshot(locale_snapshot_version=2))
    assert rules(result) == {"RF-9"}
    result = plan(build_snapshot(), locale_catalog=LocaleCatalog(None, ()))
    assert rules(result) == {"RF-9"}
    result = plan(build_snapshot(), country_catalog=CountryCatalog(None, ()))
    assert rules(result) == {"RF-9"}


def test_an_unmapped_database_constraint_is_rejected_as_an_incorporation_failure() -> None:
    class Rejecting:
        @contextmanager
        def transaction(self) -> Iterator[Any]:
            raise ConstraintRejected("constraint_sin_mapa", "23514")
            yield

    result = incorporate_snapshot(build_snapshot(), cast(TimeZoneRepository, Rejecting()))
    assert result.outcome is Outcome.REJECTED
    assert [violation.rule for violation in result.violations] == ["RF-10"]


@pytest.mark.parametrize("profile", ["tzdb-iana-v2", "TZDB-IANA-V1", "tzdb-iana-v1 "])
def test_an_unsupported_tzdb_profile_is_rejected(profile: str) -> None:
    result = plan(build_snapshot(tzdb={**tzdb_default(), "profile": profile}))
    assert rules(result) == {"RF-9"}
    assert "tzdb-iana-v1" in result.violations[0].message


def test_a_new_association_with_an_inactive_country_is_rejected() -> None:
    result = plan(build_snapshot(), country_catalog=countries_with_inactive("CA"))
    assert rules(result) == {"RF-7"}
    [violation] = result.violations
    assert country_id("CA") in violation.message and "inactive" in violation.message


def test_published_associations_survive_their_country_becoming_inactive() -> None:
    current = state_of(build_snapshot())
    inactive = countries_with_inactive("CA")
    kept = plan(build_snapshot(), current=current, country_catalog=inactive)
    assert kept.ok, kept.violations
    associations = associations_default()
    associations[3]["source"] = "zone.tab (sintético)"
    reconciled = plan(
        build_snapshot(country_timezones=associations), current=current, country_catalog=inactive
    )
    assert reconciled.ok, reconciled.violations
    # otra zona para el mismo país inactive sí es una asociación nueva
    extra = [
        *associations_default(),
        {"country_id": country_id("CA"), "timezone_id": timezone_id("ny"), "source": "zone.tab"},
    ]
    rejected_plan = plan(
        build_snapshot(country_timezones=extra), current=current, country_catalog=inactive
    )
    assert rules(rejected_plan) == {"RF-7"} and len(rejected_plan.violations) == 1


@pytest.mark.parametrize("kind", ["alias", "zone"])
def test_a_withheld_name_can_be_published_later_as_alias_or_as_zone(kind: str) -> None:
    """CA-14: omitir un nombre no lo compromete; después entra como alias o como zona."""
    without = [a for a in aliases_default() if a["alias"] != "US/Eastern"]
    published = state_of(build_snapshot(aliases=without))
    if kind == "alias":
        later = build_snapshot(2)
    else:
        zone = {
            "timezone_id": timezone_id("later"),
            "iana_name": "US/Eastern",
            "kind": "geographic",
            "status": "active",
        }
        later = build_snapshot(2, aliases=without, timezones=[*timezones_default(), zone])

    assert not plan(later, current=published).violations
