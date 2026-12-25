"""RNF-4, RNF-6: el contrato de arquitectura existe y el check de AI-NATIVE da PASS."""

import json
import subprocess
from pathlib import Path
from typing import Any

from tests.fixtures.ai_native import architecture_check

ROOT = Path(__file__).resolve().parents[2]
LOCALES = "src/gi_common_reference/locales"
REGIONS = "src/gi_common_reference/regions"
COUNTRIES = "src/gi_common_reference/countries"
CURRENCIES = "src/gi_common_reference/currencies"
UNITS = "src/gi_common_reference/units"
SUBDIVISIONS = "src/gi_common_reference/subdivisions"
TIMEZONES = "src/gi_common_reference/timezones"
LAYERS = ("domain", "application", "infrastructure", "interfaces")


def _contract() -> dict[str, Any]:
    contract: dict[str, Any] = json.loads((ROOT / "architecture.json").read_text(encoding="utf-8"))
    return contract


def test_architecture_json_declares_layers_and_locales_module() -> None:
    contract = _contract()
    layers = contract["layers"]
    assert set(layers) == set(LAYERS)
    assert layers["domain"]["mayDependOn"] == []
    assert "locales" in contract["modules"]
    assert contract["modules"]["locales"]["path"] == LOCALES


def test_architecture_json_declares_the_regions_module_in_every_layer() -> None:
    contract = _contract()
    assert contract["modules"]["regions"]["path"] == REGIONS
    for name in LAYERS:
        assert contract["layers"][name]["paths"] == [
            f"{LOCALES}/{name}",
            f"{REGIONS}/{name}",
            f"{COUNTRIES}/{name}",
            f"{CURRENCIES}/{name}",
            f"{UNITS}/{name}",
            f"{SUBDIVISIONS}/{name}",
            f"{TIMEZONES}/{name}",
        ]
        assert (ROOT / REGIONS / name / "__init__.py").is_file()


def test_architecture_json_declares_the_countries_module_in_every_layer() -> None:
    contract = _contract()
    assert contract["modules"]["countries"]["path"] == COUNTRIES
    for name in LAYERS:
        assert f"{COUNTRIES}/{name}" in contract["layers"][name]["paths"]
        assert (ROOT / COUNTRIES / name / "__init__.py").is_file()


def test_architecture_json_declares_the_currencies_module_in_every_layer() -> None:
    contract = _contract()
    assert contract["modules"]["currencies"]["path"] == CURRENCIES
    for name in LAYERS:
        assert f"{CURRENCIES}/{name}" in contract["layers"][name]["paths"]
        assert (ROOT / CURRENCIES / name / "__init__.py").is_file()


def test_architecture_json_declares_the_units_module_in_every_layer() -> None:
    contract = _contract()
    assert contract["modules"]["units"]["path"] == UNITS
    for name in LAYERS:
        assert f"{UNITS}/{name}" in contract["layers"][name]["paths"]
        assert (ROOT / UNITS / name / "__init__.py").is_file()


def test_architecture_json_declares_the_subdivisions_module_in_every_layer() -> None:
    contract = _contract()
    assert contract["modules"]["subdivisions"]["path"] == SUBDIVISIONS
    for name in LAYERS:
        assert f"{SUBDIVISIONS}/{name}" in contract["layers"][name]["paths"]
        assert (ROOT / SUBDIVISIONS / name / "__init__.py").is_file()


def test_architecture_json_declares_the_timezones_module_in_every_layer() -> None:
    contract = _contract()
    assert contract["modules"]["timezones"]["path"] == TIMEZONES
    for name in LAYERS:
        assert f"{TIMEZONES}/{name}" in contract["layers"][name]["paths"]
        assert (ROOT / TIMEZONES / name / "__init__.py").is_file()


def test_domain_forbids_infrastructure_and_frameworks() -> None:
    forbidden = set(_contract()["layers"]["domain"]["forbiddenImports"])
    assert {"psycopg", "fastapi", "alembic", "uvicorn"} <= forbidden


def test_ai_native_architecture_check_passes() -> None:
    result = subprocess.run(
        ["node", str(architecture_check()), "--project", str(ROOT)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "PASS" in result.stdout
