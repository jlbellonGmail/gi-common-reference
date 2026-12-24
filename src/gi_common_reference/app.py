"""Aplicación ASGI de gi-common-reference (raíz de composición de la API de solo lectura).

Arranque: `uvicorn --factory gi_common_reference.app:app_from_environment`, con
`REFERENCE_READER_DATABASE_URL` apuntando a la base con el rol `reference_reader`.

La aplicación compone siete APIs con contratos propios (D5 de 002, D14 de 003, D19 de 004, D16 de
005, D15 de 009 y la spec 010):
`/v1/time-zones*` y `/v1/openapi/time-zones.json` van a la de Time Zones;
`/v1/subdivisions*` y `/v1/openapi/subdivisions.json` van a la de Administrative Subdivisions;
`/v1/units*`, `/v1/quantity-kinds*`, `/v1/conversions*` y `/v1/openapi/units.json` van a la de
Units;
`/v1/currencies*` y `/v1/openapi/currencies.json` van a la de Currency; `/v1/countries*` y
`/v1/openapi/countries.json`, a la de Countries; `/v1/regions*`, `/v1/subregions*` y
`/v1/openapi/regions.json`, a la de Regions; todo lo demás, a la de Locale, sin cambios (su
contrato sigue en `/v1/openapi.json`).

Contratos OpenAPI: `python -m gi_common_reference.app > contracts/locales-api.v1.openapi.json`,
`python -m gi_common_reference.app regions > contracts/regions-api.v1.openapi.json`,
`python -m gi_common_reference.app countries > contracts/countries-api.v1.openapi.json`,
`python -m gi_common_reference.app currencies > contracts/currencies-api.v1.openapi.json`,
`python -m gi_common_reference.app units > contracts/units-api.v1.openapi.json` y
`python -m gi_common_reference.app subdivisions > contracts/subdivisions-api.v1.openapi.json`.
"""

import json
import os
import sys
from collections.abc import Mapping
from contextlib import AbstractContextManager
from typing import Any

from fastapi import FastAPI
from starlette.types import Receive, Scope, Send

from gi_common_reference.bootstrap import (
    country_flag_store,
    postgres_country_reader,
    postgres_currency_reader,
    postgres_reader,
    postgres_region_reader,
    postgres_subdivision_reader,
    postgres_time_zones_reader,
    postgres_units_reader,
    system_clock,
    zone_runtime,
)
from gi_common_reference.countries.interfaces.http import (
    OPENAPI_URL as COUNTRIES_OPENAPI_URL,
)
from gi_common_reference.countries.interfaces.http import (
    CountryReader,
    CountrySession,
    FlagStore,
)
from gi_common_reference.countries.interfaces.http import (
    create_api as create_countries_api,
)
from gi_common_reference.currencies.interfaces.http import (
    OPENAPI_URL as CURRENCIES_OPENAPI_URL,
)
from gi_common_reference.currencies.interfaces.http import (
    Clock,
    CurrencyReader,
    CurrencySession,
)
from gi_common_reference.currencies.interfaces.http import (
    create_api as create_currencies_api,
)
from gi_common_reference.locales.interfaces.http import LocaleReader, LocaleSession, create_api
from gi_common_reference.regions.interfaces.http import (
    OPENAPI_URL as REGIONS_OPENAPI_URL,
)
from gi_common_reference.regions.interfaces.http import (
    RegionReader,
    RegionSession,
)
from gi_common_reference.regions.interfaces.http import (
    create_api as create_regions_api,
)
from gi_common_reference.subdivisions.interfaces.http import (
    OPENAPI_URL as SUBDIVISIONS_OPENAPI_URL,
)
from gi_common_reference.subdivisions.interfaces.http import (
    SubdivisionReader,
    SubdivisionSession,
)
from gi_common_reference.subdivisions.interfaces.http import (
    create_api as create_subdivisions_api,
)
from gi_common_reference.timezones.interfaces.http import (
    OPENAPI_URL as TIME_ZONES_OPENAPI_URL,
)
from gi_common_reference.timezones.interfaces.http import (
    TimeZoneReader,
    TimeZoneSession,
    ZoneRuntime,
)
from gi_common_reference.timezones.interfaces.http import (
    create_api as create_time_zones_api,
)
from gi_common_reference.units.interfaces.http import (
    OPENAPI_URL as UNITS_OPENAPI_URL,
)
from gi_common_reference.units.interfaces.http import (
    UnitsReader,
    UnitsSession,
)
from gi_common_reference.units.interfaces.http import (
    create_api as create_units_api,
)

READER_DATABASE_URL = "REFERENCE_READER_DATABASE_URL"
REGIONS_PREFIXES = ("/v1/regions", "/v1/subregions")
COUNTRIES_PREFIXES = ("/v1/countries",)
CURRENCIES_PREFIXES = ("/v1/currencies",)
UNITS_PREFIXES = ("/v1/units", "/v1/quantity-kinds", "/v1/conversions")
SUBDIVISIONS_PREFIXES = ("/v1/subdivisions",)
TIME_ZONES_PREFIXES = ("/v1/time-zones",)


def create_app(reader: LocaleReader) -> FastAPI:
    return create_api(reader)


class CatalogApp:
    """Despacha cada request por su path a la API de Units, Currency, Countries, Regions o Locale.

    El ciclo de vida (`lifespan`) va a la de Locale: ninguna registra eventos de arranque ni de
    cierre. `currencies` es opcional para construir la aplicación sin ese catálogo (pruebas de las
    otras APIs); en producción siempre está (`app_from_environment`).
    """

    def __init__(
        self,
        locales: FastAPI,
        regions: FastAPI,
        countries: FastAPI,
        currencies: FastAPI | None = None,
        units: FastAPI | None = None,
        subdivisions: FastAPI | None = None,
        time_zones: FastAPI | None = None,
    ) -> None:
        self.locales, self.regions, self.countries = locales, regions, countries
        self.currencies = currencies
        self.units = units
        self.subdivisions = subdivisions
        self.time_zones = time_zones

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            self.subdivisions is not None
            and scope["type"] in ("http", "websocket")
            and belongs_to_subdivisions(scope["path"])
        ):
            await self.subdivisions(scope, receive, send)
        elif (
            self.time_zones is not None
            and scope["type"] in ("http", "websocket")
            and belongs_to_time_zones(scope["path"])
        ):
            await self.time_zones(scope, receive, send)
        elif (
            self.units is not None
            and scope["type"] in ("http", "websocket")
            and belongs_to_units(scope["path"])
        ):
            await self.units(scope, receive, send)
        elif (
            self.currencies is not None
            and scope["type"] in ("http", "websocket")
            and belongs_to_currencies(scope["path"])
        ):
            await self.currencies(scope, receive, send)
        elif scope["type"] in ("http", "websocket") and belongs_to_countries(scope["path"]):
            await self.countries(scope, receive, send)
        elif scope["type"] in ("http", "websocket") and belongs_to_regions(scope["path"]):
            await self.regions(scope, receive, send)
        else:
            await self.locales(scope, receive, send)


def _under(path: str, openapi_url: str, prefixes: tuple[str, ...]) -> bool:
    if path == openapi_url:
        return True
    return any(path == prefix or path.startswith(f"{prefix}/") for prefix in prefixes)


def belongs_to_regions(path: str) -> bool:
    return _under(path, REGIONS_OPENAPI_URL, REGIONS_PREFIXES)


def belongs_to_countries(path: str) -> bool:
    return _under(path, COUNTRIES_OPENAPI_URL, COUNTRIES_PREFIXES)


def belongs_to_currencies(path: str) -> bool:
    return _under(path, CURRENCIES_OPENAPI_URL, CURRENCIES_PREFIXES)


def belongs_to_units(path: str) -> bool:
    return _under(path, UNITS_OPENAPI_URL, UNITS_PREFIXES)


def belongs_to_subdivisions(path: str) -> bool:
    return _under(path, SUBDIVISIONS_OPENAPI_URL, SUBDIVISIONS_PREFIXES)


def belongs_to_time_zones(path: str) -> bool:
    return _under(path, TIME_ZONES_OPENAPI_URL, TIME_ZONES_PREFIXES)


def create_catalog_app(
    locale_reader: LocaleReader,
    region_reader: RegionReader,
    country_reader: CountryReader,
    flag_store: FlagStore,
    currency_reader: CurrencyReader | None = None,
    clock: Clock | None = None,
    units_reader: UnitsReader | None = None,
    subdivisions_reader: SubdivisionReader | None = None,
    time_zones_reader: TimeZoneReader | None = None,
    time_zone_runtime: ZoneRuntime | None = None,
) -> CatalogApp:
    currencies = (
        None
        if currency_reader is None or clock is None
        else create_currencies_api(currency_reader, clock)
    )
    time_zones = (
        None
        if time_zones_reader is None or time_zone_runtime is None
        else create_time_zones_api(time_zones_reader, time_zone_runtime)
    )
    return CatalogApp(
        create_app(locale_reader),
        create_regions_api(region_reader),
        create_countries_api(country_reader, flag_store),
        currencies,
        None if units_reader is None else create_units_api(units_reader),
        None if subdivisions_reader is None else create_subdivisions_api(subdivisions_reader),
        time_zones,
    )


def app_from_environment(environ: Mapping[str, str] | None = None) -> CatalogApp:
    """La API usa solo la URL de lectura: nunca la del cargador."""
    env = os.environ if environ is None else environ
    conninfo = env.get(READER_DATABASE_URL)
    if not conninfo:
        raise RuntimeError(f"falta la variable de entorno {READER_DATABASE_URL}")
    return create_catalog_app(
        postgres_reader(conninfo),
        postgres_region_reader(conninfo),
        postgres_country_reader(conninfo),
        country_flag_store(),
        postgres_currency_reader(conninfo),
        system_clock(),
        postgres_units_reader(conninfo),
        postgres_subdivision_reader(conninfo),
        postgres_time_zones_reader(conninfo),
        zone_runtime(),
    )


def openapi_document() -> dict[str, Any]:
    reader: LocaleReader = _UnusedLocaleReader()
    return create_app(reader).openapi()


def regions_openapi_document() -> dict[str, Any]:
    reader: RegionReader = _UnusedRegionReader()
    return create_regions_api(reader).openapi()


def countries_openapi_document() -> dict[str, Any]:
    reader: CountryReader = _UnusedCountryReader()
    return create_countries_api(reader, country_flag_store()).openapi()


def currencies_openapi_document() -> dict[str, Any]:
    reader: CurrencyReader = _UnusedCurrencyReader()
    return create_currencies_api(reader, system_clock()).openapi()


def units_openapi_document() -> dict[str, Any]:
    reader: UnitsReader = _UnusedUnitsReader()
    return create_units_api(reader).openapi()


def subdivisions_openapi_document() -> dict[str, Any]:
    reader: SubdivisionReader = _UnusedSubdivisionReader()
    return create_subdivisions_api(reader).openapi()


def time_zones_openapi_document() -> dict[str, Any]:
    reader: TimeZoneReader = _UnusedTimeZoneReader()
    return create_time_zones_api(reader, zone_runtime()).openapi()


class _UnusedLocaleReader:
    """Para generar el OpenAPI no hace falta ninguna base."""

    def session(self) -> AbstractContextManager[LocaleSession]:
        raise RuntimeError("este lector no se usa para generar el contrato")


class _UnusedRegionReader:
    def session(self) -> AbstractContextManager[RegionSession]:
        raise RuntimeError("este lector no se usa para generar el contrato")


class _UnusedCountryReader:
    def session(self) -> AbstractContextManager[CountrySession]:
        raise RuntimeError("este lector no se usa para generar el contrato")


class _UnusedCurrencyReader:
    def session(self) -> AbstractContextManager[CurrencySession]:
        raise RuntimeError("este lector no se usa para generar el contrato")


class _UnusedUnitsReader:
    def session(self) -> AbstractContextManager[UnitsSession]:
        raise RuntimeError("este lector no se usa para generar el contrato")


class _UnusedSubdivisionReader:
    def session(self) -> AbstractContextManager[SubdivisionSession]:
        raise RuntimeError("este lector no se usa para generar el contrato")


class _UnusedTimeZoneReader:
    def session(self) -> AbstractContextManager[TimeZoneSession]:
        raise RuntimeError("este lector no se usa para generar el contrato")


if __name__ == "__main__":
    documents = {
        "regions": regions_openapi_document,
        "countries": countries_openapi_document,
        "currencies": currencies_openapi_document,
        "units": units_openapi_document,
        "subdivisions": subdivisions_openapi_document,
        "time-zones": time_zones_openapi_document,
    }
    selected = documents.get(sys.argv[1] if sys.argv[1:] else "", openapi_document)
    print(json.dumps(selected(), indent=2, ensure_ascii=False))
