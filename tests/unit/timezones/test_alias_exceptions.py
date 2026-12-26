"""Excepciones de alias del perfil (spec 010, D-1 y CA-14): lo omitido no queda comprometido."""

import pytest

from tests.fixtures.timezones import aliases_default, build_snapshot, timezone_id, timezones_default
from tests.unit.timezones.test_catalog import plan, state_of


@pytest.mark.parametrize("kind", ["alias", "zone"])
def test_a_withheld_name_can_be_published_later_as_alias_or_as_zone(kind: str) -> None:
    without = [a for a in aliases_default() if a["alias"] != "US/Eastern"]
    omitting = build_snapshot(aliases=without)
    assert not plan(omitting).violations
    published = state_of(omitting)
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

    result = plan(later, current=published)
    assert not result.violations
    added = result.new_aliases if kind == "alias" else result.new_timezones
    assert "US/Eastern" in str(added)
