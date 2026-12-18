"""Carga de política de locales obligatorios y perfil de selección empaquetados."""

import json
import re
from importlib import resources
from typing import Any

from gi_common_reference.subdivisions.domain.errors import SchemaLoadError
from gi_common_reference.subdivisions.domain.policy import (
    CountrySelectionProfile,
    RequiredLocale,
    RequiredLocales,
    SelectionProfile,
)

POLICY_PACKAGE = "gi_common_reference.subdivisions.infrastructure"
POLICY_RESOURCE = "required-locales.v1.json"
PROFILE_RESOURCE = "selection-profile.v1.json"
UUID_FORMAT = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def load_required_locales() -> RequiredLocales:
    try:
        text = resources.files(POLICY_PACKAGE).joinpath(POLICY_RESOURCE).read_text("utf-8")
        document = json.loads(text)
    except (OSError, ValueError, ModuleNotFoundError) as error:
        raise SchemaLoadError(
            f"no se pudo cargar la política {POLICY_RESOURCE} del paquete: {type(error).__name__}"
        ) from error
    return parse_required_locales(document)


def parse_required_locales(document: Any) -> RequiredLocales:
    if not isinstance(document, dict):
        raise SchemaLoadError(f"la política {POLICY_RESOURCE} no es un objeto JSON")
    version, items = document.get("policy_version"), document.get("locales")
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise SchemaLoadError(f"la política {POLICY_RESOURCE} no tiene policy_version válida")
    if not isinstance(items, list) or not items:
        raise SchemaLoadError(f"la política {POLICY_RESOURCE} no lista ningún locale")
    locales: list[RequiredLocale] = []
    for item in items:
        locale_id = item.get("locale_id") if isinstance(item, dict) else None
        code = item.get("code") if isinstance(item, dict) else None
        if not isinstance(locale_id, str) or not UUID_FORMAT.fullmatch(locale_id):
            raise SchemaLoadError(f"la política {POLICY_RESOURCE} tiene un locale_id inválido")
        if not isinstance(code, str) or not code:
            raise SchemaLoadError(f"la política {POLICY_RESOURCE} tiene un locale sin código")
        locales.append(RequiredLocale(locale_id, code))
    if len({item.locale_id for item in locales}) != len(locales):
        raise SchemaLoadError(f"la política {POLICY_RESOURCE} repite un locale_id")
    return RequiredLocales(version, tuple(locales))


def load_selection_profile() -> SelectionProfile:
    try:
        text = resources.files(POLICY_PACKAGE).joinpath(PROFILE_RESOURCE).read_text("utf-8")
        document = json.loads(text)
    except (OSError, ValueError, ModuleNotFoundError) as error:
        raise SchemaLoadError(
            f"no se pudo cargar el perfil {PROFILE_RESOURCE} del paquete: {type(error).__name__}"
        ) from error
    return parse_selection_profile(document)


def parse_selection_profile(document: Any) -> SelectionProfile:
    if not isinstance(document, dict):
        raise SchemaLoadError(f"el perfil {PROFILE_RESOURCE} no es un objeto JSON")
    version = document.get("profile_version")
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise SchemaLoadError(f"el perfil {PROFILE_RESOURCE} no tiene profile_version válida")
    included = document.get("included_categories")
    excluded = document.get("excluded_categories")
    if not isinstance(included, list) or not included:
        raise SchemaLoadError(f"el perfil {PROFILE_RESOURCE} no declara included_categories")
    if not isinstance(excluded, list):
        raise SchemaLoadError(f"el perfil {PROFILE_RESOURCE} no declara excluded_categories")
    if not all(isinstance(item, str) and item for item in (*included, *excluded)):
        raise SchemaLoadError(f"el perfil {PROFILE_RESOURCE} tiene categorías inválidas")
    profiles: list[CountrySelectionProfile] = []
    raw_profiles = document.get("country_profiles", [])
    if not isinstance(raw_profiles, list):
        raise SchemaLoadError(f"el perfil {PROFILE_RESOURCE} tiene country_profiles inválido")
    for item in raw_profiles:
        if not isinstance(item, dict):
            raise SchemaLoadError(f"el perfil {PROFILE_RESOURCE} tiene un país inválido")
        alpha2 = item.get("alpha2")
        inc = item.get("included", [])
        exc = item.get("excluded", [])
        if not isinstance(alpha2, str) or len(alpha2) != 2 or not alpha2.isalpha():
            raise SchemaLoadError(f"el perfil {PROFILE_RESOURCE} tiene alpha2 inválido")
        if not isinstance(inc, list) or not isinstance(exc, list):
            raise SchemaLoadError(
                f"el perfil {PROFILE_RESOURCE} tiene categorías de país inválidas"
            )
        if not all(isinstance(value, str) and value for value in (*inc, *exc)):
            raise SchemaLoadError(
                f"el perfil {PROFILE_RESOURCE} tiene categorías de país inválidas"
            )
        profiles.append(CountrySelectionProfile(alpha2.upper(), frozenset(inc), frozenset(exc)))
    if len({item.alpha2 for item in profiles}) != len(profiles):
        raise SchemaLoadError(f"el perfil {PROFILE_RESOURCE} repite un país")
    return SelectionProfile(
        version,
        frozenset(included),
        frozenset(excluded),
        tuple(profiles),
    )
