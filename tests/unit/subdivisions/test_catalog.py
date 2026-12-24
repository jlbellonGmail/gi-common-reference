"""Pruebas del dominio puro de Administrative Subdivisions (spec 009)."""

import copy
from typing import Any

from gi_common_reference.subdivisions.domain.catalog import incoming_from, plan_catalog_changes
from gi_common_reference.subdivisions.domain.digest import content_digest, content_digest_matches
from gi_common_reference.subdivisions.domain.model import (
    CatalogState,
    CountryCatalog,
    CountryInfo,
    LocaleCatalog,
    LocaleInfo,
)
from gi_common_reference.subdivisions.domain.snapshot import (
    Classification,
    HistoricalSnapshot,
    evaluate_snapshot,
)
from tests.fixtures import countries as countries_fx
from tests.fixtures import subdivisions as fx
from tests.fixtures.regions import EN, ES, FR


def locale_catalog() -> LocaleCatalog:
    return LocaleCatalog(
        1,
        (
            LocaleInfo(EN, "en", "active"),
            LocaleInfo(ES, "es", "active"),
            LocaleInfo(FR, "fr", "active"),
        ),
    )


def country_catalog() -> CountryCatalog:
    return CountryCatalog(
        1,
        frozenset({1}),
        tuple(
            CountryInfo(countries_fx.country_id(key), key, "active")
            for key in countries_fx.DEFAULT_KEYS
        ),
    )


def check(document: dict[str, Any], state: CatalogState | None = None) -> Any:
    return plan_catalog_changes(
        incoming_from(document),
        state or CatalogState(),
        locale_catalog(),
        country_catalog(),
        fx.POLICY,
        fx.PROFILE,
    )


def issued(document: dict[str, Any]) -> list[str]:
    plan = check(document)
    return [violation.rule for violation in plan.violations]


def test_the_synthetic_v1_snapshot_is_valid_and_sealed() -> None:
    document = fx.snapshot_v1()
    assert content_digest_matches(document)
    plan = check(document)
    assert not plan.violations
    assert len(plan.new_subdivisions) == len(fx.DEFAULT_KEYS)
    assert {item.status for item in plan.coverage} == {
        "complete",
        "pending",
        "not_applicable",
    }


def test_digest_parity_with_locale_vectors() -> None:
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parents[3]
    vectors = json.loads(
        (root / "contracts" / "locale-snapshot.v1.vectors.json").read_text(encoding="utf-8")
    )
    for vector in vectors["content_digest"]:
        assert content_digest(vector["document"]) == vector["digest"]


def test_an_invalid_digest_is_rejected() -> None:
    document = copy.deepcopy(fx.snapshot_v1())
    document["content_digest"] = "sha256:" + "0" * 64
    decision = evaluate_snapshot(document, [])
    assert decision.rejected and decision.violations[0].rule == "CA-6"
    assert not content_digest_matches(document)


def test_admission_a_b_c_d() -> None:
    v1 = fx.snapshot_v1()
    assert evaluate_snapshot(v1, []).proceeds
    known = [HistoricalSnapshot(1, v1["content_digest"])]
    assert evaluate_snapshot(v1, known).classification is Classification.A
    changed = fx.seal({**copy.deepcopy(v1), "subdivisions": copy.deepcopy(v1["subdivisions"])[:-1]})
    same_version = evaluate_snapshot(changed, known)
    assert same_version.classification is Classification.B and same_version.rejected
    newer_history = [HistoricalSnapshot(2, "sha256:" + "0" * 64)]
    older = evaluate_snapshot(v1, newer_history)
    assert older.classification is Classification.C and older.rejected
    assert evaluate_snapshot(changed, []).proceeds


def test_invalid_code_format_and_country_prefix() -> None:
    document = fx.snapshot_v1()
    document["subdivisions"][0]["iso_code"] = "ar-b"
    assert "CA-1" in issued(fx.seal(document))
    document = fx.snapshot_v1()
    document["subdivisions"][0]["iso_code"] = "US-B"
    assert "CA-1" in issued(fx.seal(document))


def test_excluded_or_unknown_category_is_rejected() -> None:
    document = fx.snapshot_v1()
    document["subdivisions"][0]["category"] = "department"
    violations = check(fx.seal(document)).violations
    assert any(v.rule == "CA-4" for v in violations)
    document = fx.snapshot_v1()
    document["subdivisions"][0]["category"] = "unknown"
    assert "CA-4" in issued(fx.seal(document))
    document = fx.snapshot_v1()
    for item in document["subdivisions"]:
        if item["subdivision_id"] == fx.subdivision_id("us-ca"):
            item["category"] = "province"
    assert any("no incluida" in v.message for v in check(fx.seal(document)).violations)
    document = fx.snapshot_v1()
    for item in document["subdivisions"]:
        if item["subdivision_id"] == fx.subdivision_id("ar-b"):
            item["category"] = "state"
    assert any("no incluida" in v.message for v in check(fx.seal(document)).violations)


def test_country_and_locale_must_exist_and_required_locales_are_enforced() -> None:
    document = fx.snapshot_v1()
    document["subdivisions"][0]["country_id"] = "00000000-0000-4000-8000-000000000000"
    assert "CA-1" in issued(fx.seal(document))
    document = fx.snapshot_v1()
    document["subdivision_names"] = [
        item
        for item in document["subdivision_names"]
        if not (item["subdivision_id"] == fx.subdivision_id("ar-b") and item["locale_id"] == fx.ES)
    ]
    assert "CA-1" in issued(fx.seal(document))
    document = fx.snapshot_v1()
    document["subdivision_names"].append(
        {
            "subdivision_id": fx.subdivision_id("ar-b"),
            "locale_id": "00000000-0000-4000-8000-000000000000",
            "name": "X",
        }
    )
    assert "CA-1" in issued(fx.seal(document))


def test_coverage_states_and_justification() -> None:
    document = fx.snapshot_v1()
    document["coverage"] = [
        c for c in document["coverage"] if c["country_id"] != countries_fx.country_id("PR")
    ]
    assert "CA-4" in issued(fx.seal(document))
    document = fx.snapshot_v1()
    for item in document["coverage"]:
        if item["country_id"] == countries_fx.country_id("PR"):
            item["status"] = "complete"
    assert "CA-4" in issued(fx.seal(document))
    document = fx.snapshot_v1()
    for item in document["coverage"]:
        if item["country_id"] == countries_fx.country_id("AR"):
            item["justification"] = " "
    assert "CA-4" in issued(fx.seal(document))
    document = fx.snapshot_v1()
    for item in document["subdivisions"]:
        if item["country_id"] == countries_fx.country_id("AR"):
            item["status"] = "inactive"
            item["valid_to"] = "2027-01-01"
    plan = check(fx.seal(document))
    assert not plan.violations
    ar_coverage = next(c for c in plan.coverage if c.country_id == countries_fx.country_id("AR"))
    assert ar_coverage.status == "complete"


def test_successors_must_exist_and_have_no_cycles_and_only_inactive() -> None:
    document = fx.snapshot_v1()
    key_index = next(
        i
        for i, item in enumerate(document["subdivisions"])
        if item["subdivision_id"] == fx.subdivision_id("ar-j")
    )
    document["subdivisions"][key_index].update(
        status="inactive",
        valid_to="2026-01-01",
        successor_subdivision_ids=["00000000-0000-4000-8000-000000000000"],
    )
    assert "CA-2" in issued(fx.seal(document))
    document = fx.snapshot_v1()
    document["subdivisions"][key_index]["successor_subdivision_ids"] = [fx.subdivision_id("ar-b")]
    assert "CA-2" in issued(fx.seal(document))  # active con sucesores
    a = next(
        i
        for i, item in enumerate(document["subdivisions"])
        if item["subdivision_id"] == fx.subdivision_id("ar-j")
    )
    b = next(
        i
        for i, item in enumerate(document["subdivisions"])
        if item["subdivision_id"] == fx.subdivision_id("ar-b")
    )
    document["subdivisions"][a].update(
        status="inactive",
        valid_to="2026-01-01",
        successor_subdivision_ids=[fx.subdivision_id("ar-b")],
    )
    document["subdivisions"][b].update(
        status="inactive",
        valid_to="2026-01-01",
        successor_subdivision_ids=[fx.subdivision_id("ar-j")],
    )
    assert any("ciclo" in v.message for v in check(fx.seal(document)).violations)


def test_retired_validity_and_identity_omission() -> None:
    document = fx.snapshot_v1()
    document["subdivisions"][0].update(status="inactive", valid_to=None)
    assert "CA-1" in issued(fx.seal(document))
    document = fx.snapshot_v1()
    document["subdivisions"][0].update(status="inactive", valid_to="2025-01-01")
    assert "CA-1" in issued(fx.seal(document))
    state = CatalogState(subdivisions=tuple(incoming_from(fx.snapshot_v1()).subdivisions))
    shortened = fx.snapshot_v1()
    shortened["subdivisions"] = shortened["subdivisions"][:-1]
    assert "CA-2" in [v.rule for v in check(fx.seal(shortened), state).violations]


def test_recode_requires_declaration_and_preserves_identity() -> None:
    v1 = fx.snapshot_v1()
    state = CatalogState(
        subdivisions=tuple(incoming_from(v1).subdivisions),
        names=tuple(incoming_from(v1).names),
        aliases=tuple(incoming_from(v1).aliases),
        coverage=tuple(incoming_from(v1).coverage),
    )
    v2 = fx.snapshot_v2()
    for item in v2["subdivisions"]:
        if item["subdivision_id"] == fx.subdivision_id("us-ca"):
            item["iso_code"] = "US-CF"
    assert "CA-2" in [v.rule for v in check(fx.seal(v2), state).violations]
    v2["recodings"] = [
        {
            "subdivision_id": fx.subdivision_id("us-ca"),
            "previous": {"iso_code": "US-CA"},
            "new": {"iso_code": "US-CF"},
            "provenance": fx.recoding_provenance(),
        }
    ]
    plan = check(fx.seal(v2), state)
    assert not plan.violations
    assert plan.recodings and plan.recodings[0].new_code == "US-CF"


def test_published_subdivision_cannot_change_country() -> None:
    v1 = fx.snapshot_v1()
    state = CatalogState(
        subdivisions=tuple(incoming_from(v1).subdivisions),
        names=tuple(incoming_from(v1).names),
        aliases=tuple(incoming_from(v1).aliases),
        coverage=tuple(incoming_from(v1).coverage),
    )
    v2 = fx.snapshot_v2()
    for item in v2["subdivisions"]:
        if item["subdivision_id"] == fx.subdivision_id("ar-b"):
            item["country_id"] = countries_fx.country_id("US")
            item["iso_code"] = "US-B"
    v2["recodings"] = [
        {
            "subdivision_id": fx.subdivision_id("ar-b"),
            "previous": {"iso_code": "AR-B"},
            "new": {"iso_code": "US-B"},
            "provenance": fx.recoding_provenance(),
        }
    ]
    assert any(
        "no puede cambiar de país" in v.message for v in check(fx.seal(v2), state).violations
    )


def test_profile_alpha2_must_exist_in_countries() -> None:
    from gi_common_reference.subdivisions.domain.policy import (
        CountrySelectionProfile,
        SelectionProfile,
    )

    profile = SelectionProfile(
        1,
        fx.PROFILE.included_categories,
        fx.PROFILE.excluded_categories,
        (
            *fx.PROFILE.country_profiles,
            CountrySelectionProfile("ZZ", frozenset({"province"}), frozenset()),
        ),
    )
    plan = plan_catalog_changes(
        incoming_from(fx.snapshot_v1()),
        CatalogState(),
        locale_catalog(),
        country_catalog(),
        fx.POLICY,
        profile,
    )
    assert any("alpha2 'ZZ'" in v.message for v in plan.violations)


def test_reassignment_of_foreign_code_requires_declaration() -> None:
    v2 = fx.snapshot_v2()
    state = CatalogState(
        subdivisions=tuple(incoming_from(v2).subdivisions),
        names=tuple(incoming_from(v2).names),
        aliases=tuple(incoming_from(v2).aliases),
        coverage=tuple(incoming_from(v2).coverage),
    )
    v3 = copy.deepcopy(v2)
    v3["snapshot_version"] = 3
    new_id = str(__import__("uuid").uuid5(fx.NAMESPACE, "subdivision:ar-reassigned"))
    v3["subdivisions"].append(
        {
            "subdivision_id": new_id,
            "country_id": countries_fx.country_id("AR"),
            "iso_code": "AR-J",
            "category": "province",
            "status": "active",
            "valid_from": "2026-01-01",
            "valid_to": None,
            "successor_subdivision_ids": [],
        }
    )
    v3["subdivision_names"] += [
        {"subdivision_id": new_id, "locale_id": fx.EN, "name": "San Juan nuevo"},
        {"subdivision_id": new_id, "locale_id": fx.ES, "name": "San Juan nuevo"},
    ]
    assert "CA-2" in [v.rule for v in check(fx.seal(v3), state).violations]
    v3["code_reassignments"] = [
        {
            "subdivision_id": new_id,
            "code": "AR-J",
            "provenance": fx.recoding_provenance("reasigna AR-J"),
        }
    ]
    assert not check(fx.seal(v3), state).violations


def test_active_code_collision_and_alias_normalization() -> None:
    document = fx.snapshot_v1()
    for item in document["subdivisions"]:
        if item["subdivision_id"] == fx.subdivision_id("ar-c"):
            item["iso_code"] = "AR-B"
    assert any("comparten" in v.message for v in check(fx.seal(document)).violations)
    document = fx.snapshot_v1()
    document["subdivision_aliases"].append(
        {"subdivision_id": fx.subdivision_id("ar-b"), "locale_id": fx.EN, "alias": "pba"}
    )
    assert "CA-1" in issued(fx.seal(document))
