"""API pública de solo lectura `/v1/time-zones` (contrato del módulo Time Zones).

Todas las respuestas llevan `snapshot_version`: `{snapshot_version, data}` si hay resultado o
`{snapshot_version, error}` si no (`null` con el catálogo vacío). Consultas: 200, no encontrado 404,
entrada inválida 422, falla técnica 503. No hay operaciones de escritura (405). Una ruta desconocida
(404 `not_found`) o un método no permitido (405 `method_not_allowed`) usan el mismo sobre, con
`snapshot_version` `null`.
"""

import logging
from typing import Annotated, Any, Literal

from fastapi import APIRouter, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from gi_common_reference.timezones.application.queries import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    LookupStatus,
    PublicationMetadata,
    get_publication,
    get_timezone_by_id,
    list_timezones,
    list_timezones_by_country,
    resolve_identifier,
)
from gi_common_reference.timezones.domain.ports import (
    ReaderUnavailable,
    TimeZoneReader,
    TimeZoneSession,
    TimeZoneView,
    ZoneRuntime,
)

__all__ = ["OPENAPI_URL", "TimeZoneReader", "TimeZoneSession", "ZoneRuntime", "create_api"]

OPENAPI_URL = "/v1/openapi/time-zones.json"
logger = logging.getLogger(__name__)


class TimeZone(BaseModel):
    timezone_id: str = Field(description="Identidad estable (UUID).")
    iana_name: str = Field(description="Nombre IANA oficial; se conserva la escritura oficial.")
    kind: Literal["geographic", "fixed_offset"]
    status: Literal["active", "inactive"]
    aliases: list[str] = Field(description="Alias que resuelven a esta zona (sin duplicar zonas).")
    country_ids: list[str] = Field(description="Países asociados; puede estar vacío.")
    label: str = Field(description="Etiqueta localizada o el nombre IANA como fallback.")
    label_source: str | None = Field(description="Fuente de la localización, si se usó una.")
    label_fallback: bool = Field(
        description="true si se pidió un locale sin localización y se usó el nombre IANA."
    )


class ResolutionData(BaseModel):
    identifier: str = Field(description="Identificador recibido, tal cual.")
    match: Literal["canonical", "alias"]
    timezone: TimeZone = Field(description="Destino resuelto; siempre el timezone canónico.")


class TimeZonePage(BaseModel):
    items: list[TimeZone]
    total: int
    limit: int
    offset: int


class TzdbFile(BaseModel):
    name: str
    sha256: str


class ProvenanceSource(BaseModel):
    role: str
    name: str
    edition: str
    retrieved_at: str
    location: str
    checksum: str
    license: str


class RuntimeInfo(BaseModel):
    engine: str = Field(description="Motor temporal del runtime (p. ej. python-zoneinfo).")
    tzdb_version: str | None = Field(
        description=(
            "Edición tzdb IANA de la fuente que usa el motor para las zonas active (datos del "
            "sistema o paquete tzdata), o null si no se puede determinar o hay varias; "
            "distinta de tzdb_version del catálogo."
        )
    )
    compatible: bool = Field(
        description="true si todas las zonas active del catálogo están disponibles en el runtime."
    )
    unavailable_zones: list[str] = Field(
        description="Zonas active del catálogo que el runtime no puede cargar."
    )


class PublicationData(BaseModel):
    catalog_snapshot_version: int | None = Field(
        description="Versión del catálogo Time Zones (distinta de la versión tzdb del motor)."
    )
    tzdb_version: str | None = Field(
        description="Versión tzdb con la que se construyó el catálogo."
    )
    tzdb_profile: str | None
    tzdb_files: list[TzdbFile]
    provenance_sources: list[ProvenanceSource]
    locale_snapshot_version: int | None
    country_snapshot_version: int | None
    runtime: RuntimeInfo


class TimeZoneEnvelope(BaseModel):
    snapshot_version: int | None
    data: TimeZone


class ResolutionEnvelope(BaseModel):
    snapshot_version: int | None
    data: ResolutionData


class TimeZoneListEnvelope(BaseModel):
    snapshot_version: int | None
    data: list[TimeZone]


class TimeZonePageEnvelope(BaseModel):
    snapshot_version: int | None
    data: TimeZonePage


class PublicationEnvelope(BaseModel):
    snapshot_version: int | None
    data: PublicationData


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorEnvelope(BaseModel):
    snapshot_version: int | None
    error: ErrorBody


NOT_FOUND: dict[int | str, dict[str, Any]] = {
    404: {"model": ErrorEnvelope, "description": "No encontrado."}
}
INVALID: dict[int | str, dict[str, Any]] = {
    422: {"model": ErrorEnvelope, "description": "Parámetro inválido."}
}
UNAVAILABLE: dict[int | str, dict[str, Any]] = {
    503: {"model": ErrorEnvelope, "description": "Falla técnica."}
}

QQuery = Annotated[
    str | None,
    Query(description="Texto de búsqueda; tolera mayúsculas y acentos. Vacío es 422."),
]
CountryQuery = Annotated[
    str | None, Query(description="Filtra por country_id (UUID de Countries).")
]
LocaleQuery = Annotated[
    str | None,
    Query(
        description=(
            "Locale para etiqueta y términos de búsqueda. Sin localización se usa el nombre "
            "IANA como fallback documentado (`label_fallback=true`)."
        )
    ),
]
InactiveQuery = Annotated[bool, Query(description="Incluye también las zonas `inactive`.")]
LimitQuery = Annotated[int, Query(description=f"Tamaño de página (1..{MAX_LIMIT}).")]
OffsetQuery = Annotated[int, Query(description="Desplazamiento (>= 0).")]


def _timezone(view: TimeZoneView) -> dict[str, Any]:
    record = view.record
    return {
        "timezone_id": record.timezone_id,
        "iana_name": record.iana_name,
        "kind": record.kind,
        "status": record.status,
        "aliases": list(view.aliases),
        "country_ids": list(view.country_ids),
        "label": view.label,
        "label_source": view.label_source,
        "label_fallback": view.label_fallback,
    }


def _error(status: int, snapshot_version: int | None, code: str, message: str) -> JSONResponse:
    body = {"snapshot_version": snapshot_version, "error": {"code": code, "message": message}}
    return JSONResponse(status_code=status, content=body)


def _publication(item: PublicationMetadata) -> dict[str, Any]:
    return {
        "catalog_snapshot_version": item.catalog_snapshot_version,
        "tzdb_version": item.tzdb_version,
        "tzdb_profile": item.tzdb_profile,
        "tzdb_files": [{"name": f.name, "sha256": f.sha256} for f in item.tzdb_files],
        "provenance_sources": [
            {
                "role": s.role,
                "name": s.name,
                "edition": s.edition,
                "retrieved_at": s.retrieved_at,
                "location": s.location,
                "checksum": s.checksum,
                "license": s.license,
            }
            for s in item.provenance_sources
        ],
        "locale_snapshot_version": item.locale_snapshot_version,
        "country_snapshot_version": item.country_snapshot_version,
        "runtime": {
            "engine": item.engine,
            "tzdb_version": item.runtime_tzdb_version,
            "compatible": item.compatible,
            "unavailable_zones": list(item.unavailable_zones),
        },
    }


def create_api(reader: TimeZoneReader, runtime: ZoneRuntime) -> FastAPI:
    app = FastAPI(
        title="gi-common-reference: time-zones",
        version="1.0.0",
        description=(
            "Catálogo global de zonas horarias IANA: identidad estable, nombres oficiales, alias "
            "sin cadenas, asociaciones con países y localizaciones opcionales. Sin offsets, DST, "
            "transiciones ni límites geográficos: la conversión pertenece al motor temporal."
        ),
        docs_url=None,
        redoc_url=None,
        openapi_url=OPENAPI_URL,
        redirect_slashes=False,
    )
    router = APIRouter(prefix="/v1/time-zones", tags=["time-zones"])

    @router.get(
        "/version",
        operation_id="getTimeZonePublication",
        summary="Metadatos de publicación y compatibilidad con el motor temporal del runtime",
        response_model=PublicationEnvelope,
    )
    def publication() -> Any:
        item = get_publication(reader, runtime)
        return {"snapshot_version": item.snapshot_version, "data": _publication(item)}

    @router.get(
        "/resolve/{identifier:path}",
        operation_id="resolveTimeZoneIdentifier",
        summary="Resolver nombre IANA o alias a la zona canónica",
        response_model=ResolutionEnvelope,
        responses={**NOT_FOUND, **INVALID},
    )
    def resolve(identifier: str, locale_id: LocaleQuery = None) -> Any:
        result = resolve_identifier(reader, identifier, locale_id)
        if result.status is LookupStatus.INVALID:
            return _error(422, result.snapshot_version, result.error, result.detail)
        if result.status is LookupStatus.NOT_FOUND or result.item is None:
            return _error(404, result.snapshot_version, result.error, result.detail)
        item = result.item
        return {
            "snapshot_version": result.snapshot_version,
            "data": {
                "identifier": item.identifier,
                "match": item.match,
                "timezone": _timezone(item.timezone),
            },
        }

    @router.get(
        "/by-country/{country_id}",
        operation_id="listCountryTimeZones",
        summary="Listar las zonas asociadas a un país, ordenadas por nombre IANA",
        response_model=TimeZoneListEnvelope,
        responses={**NOT_FOUND, **INVALID},
    )
    def by_country(
        country_id: str,
        locale_id: LocaleQuery = None,
        include_inactive: InactiveQuery = False,
    ) -> Any:
        result = list_timezones_by_country(reader, country_id, locale_id, include_inactive)
        if result.status is LookupStatus.INVALID:
            return _error(422, result.snapshot_version, result.error, result.detail)
        if result.status is LookupStatus.NOT_FOUND:
            return _error(404, result.snapshot_version, result.error, result.detail)
        return {
            "snapshot_version": result.snapshot_version,
            "data": [_timezone(item) for item in result.items],
        }

    @router.get(
        "/{timezone_id}",
        operation_id="getTimeZoneById",
        summary="Obtener una zona por su timezone_id estable",
        response_model=TimeZoneEnvelope,
        responses={**NOT_FOUND, **INVALID},
    )
    def by_id(timezone_id: str, locale_id: LocaleQuery = None) -> Any:
        result = get_timezone_by_id(reader, timezone_id, locale_id)
        if result.status is LookupStatus.INVALID:
            return _error(422, result.snapshot_version, result.error, result.detail)
        if result.status is LookupStatus.NOT_FOUND or result.item is None:
            return _error(404, result.snapshot_version, "timezone_not_found", result.detail)
        return {"snapshot_version": result.snapshot_version, "data": _timezone(result.item)}

    @router.get(
        "",
        operation_id="listTimeZones",
        summary="Buscar y listar zonas por texto, país opcional y locale, con paginación",
        response_model=TimeZonePageEnvelope,
        responses={**NOT_FOUND, **INVALID},
    )
    def listing(
        q: QQuery = None,
        country_id: CountryQuery = None,
        locale_id: LocaleQuery = None,
        include_inactive: InactiveQuery = False,
        limit: LimitQuery = DEFAULT_LIMIT,
        offset: OffsetQuery = 0,
    ) -> Any:
        result = list_timezones(
            reader,
            q=q,
            country_id=country_id,
            locale_id=locale_id,
            include_inactive=include_inactive,
            limit=limit,
            offset=offset,
        )
        if result.status is LookupStatus.INVALID:
            return _error(422, result.snapshot_version, result.error, result.detail)
        if result.status is LookupStatus.NOT_FOUND:
            return _error(404, result.snapshot_version, result.error, result.detail)
        return {
            "snapshot_version": result.snapshot_version,
            "data": {
                "items": [_timezone(item) for item in result.items],
                "total": result.total,
                "limit": result.limit,
                "offset": result.offset,
            },
        }

    app.include_router(router)

    def openapi() -> dict[str, Any]:
        if app.openapi_schema:
            return app.openapi_schema
        schema = get_openapi(
            title=app.title,
            version=app.version,
            openapi_version=app.openapi_version,
            description=app.description,
            routes=app.routes,
        )
        for name in ("HTTPValidationError", "ValidationError"):
            schema["components"]["schemas"].pop(name, None)
        for path in schema["paths"].values():
            for operation in path.values():
                responses = operation["responses"]
                responses["503"] = {
                    "description": UNAVAILABLE[503]["description"],
                    "content": {
                        "application/json": {
                            "schema": {"$ref": "#/components/schemas/ErrorEnvelope"}
                        }
                    },
                }
        app.openapi_schema = schema
        return schema

    app.openapi = openapi  # type: ignore[method-assign]

    @app.exception_handler(RequestValidationError)
    async def invalid_parameter(request: Request, error: RequestValidationError) -> JSONResponse:
        names = sorted({str(part) for item in error.errors() for part in item["loc"][1:]})
        return _error(422, None, "invalid_parameter", f"parámetro inválido: {', '.join(names)}")

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, error: StarletteHTTPException) -> JSONResponse:
        code, message = {
            404: ("not_found", "no encontrado"),
            405: ("method_not_allowed", "método no permitido"),
        }.get(error.status_code, ("http_error", "error http"))
        response = _error(error.status_code, None, code, message)
        response.headers.update(error.headers or {})  # conserva `Allow` en el 405
        return response

    @app.exception_handler(ReaderUnavailable)
    async def unavailable(request: Request, error: ReaderUnavailable) -> JSONResponse:
        logger.error("catálogo no disponible en %s %s: %s", request.method, request.url.path, error)
        return _error(503, None, "technical_error", "el catálogo no está disponible")

    @app.exception_handler(Exception)
    async def unexpected(request: Request, error: Exception) -> JSONResponse:
        logger.error("error interno en %s %s", request.method, request.url.path, exc_info=error)
        return _error(500, None, "internal_error", "error interno")

    return app
