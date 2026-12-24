"""Políticas versionadas del catálogo: locales obligatorios y perfil de selección."""

from dataclasses import dataclass


@dataclass(frozen=True)
class RequiredLocale:
    locale_id: str
    code: str


@dataclass(frozen=True)
class RequiredLocales:
    version: int
    locales: tuple[RequiredLocale, ...]

    @property
    def locale_ids(self) -> frozenset[str]:
        return frozenset(item.locale_id for item in self.locales)


@dataclass(frozen=True)
class CountrySelectionProfile:
    alpha2: str
    included: frozenset[str]
    excluded: frozenset[str]


@dataclass(frozen=True)
class SelectionProfile:
    version: int
    included_categories: frozenset[str]
    excluded_categories: frozenset[str]
    country_profiles: tuple[CountrySelectionProfile, ...] = ()

    def for_country(self, alpha2: str) -> tuple[frozenset[str], frozenset[str]]:
        """Perfil efectivo del país.

        Si hay override por país, éste gobierna las categorías incluidas (no se suma al
        default) y las exclusiones globales se conservan junto a las del país. Sin override
        rige el perfil por defecto.
        """
        for override in self.country_profiles:
            if override.alpha2 == alpha2:
                return override.included, self.excluded_categories | override.excluded
        return self.included_categories, self.excluded_categories
