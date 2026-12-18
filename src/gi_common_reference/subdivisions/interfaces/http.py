"""API pública de solo lectura `/v1/subdivisions` (spec 009)."""

import logging
from typing import Annotated, Any, Literal

from fastapi import APIRouter, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from gi_common_reference.subdivisions.application.queries import (
    STATUS_FILTERS,
    Listing,
    Lookup,
    LookupStatus,
    get_coverage,
    get_subdivision,
    list_subdivisions,
    resolve_subdivision,
)
from gi_common_reference.subdivisions.domain.ports import (
    CoverageView,
    ReaderUnavailable,
    SubdivisionReader,
    SubdivisionSession,
    SubdivisionView,
)

__all__ = [
    "OPENAPI_URL",
    "SubdivisionReader",
    "SubdivisionSession",
    "create_api",
]

OPENAPI_URL = "/v1/openapi/subdivisions.json"
logger = logging.getLogger(__name__)

LocaleQuery = Annotated[
    str | None,
    Query(
        description=(
            "Locale solicitado (UUID de Locale). Si falta la traducción se usa fallback "
            "en → es y se informa el locale efectivo."
        )
    ),
]


class Subdivision(BaseModel):
    subdivision_id: str = Field(description="Identidad estable de la subdivisión (UUID).")
    country_id: str = Field(description="Identidad estable del país en Countries.")
    country_alpha2: str = Field(description="ISO 3166-1 alpha-2 del país, para mostrar.")
    iso_code: str = Field(description="Código ISO 3166-2 completo (p. ej. AR-B).")
    category: str = Field(description="Categoría administrativa normalizada.")
    status: Literal["active", "inactive"] = Field(description="Estado del registro.")
    valid_from: str = Field(description="Inicio de vigencia YYYY-MM-DD.")
    valid_to: str | None = Field(description="Fin de vigencia YYYY-MM-DD, o null si active.")
    successor_subdivision_ids: list[str] = Field(
        description="Sucesores (0..N) en orden ascendente de subdivision_id."
    )
    name: str | None = Field(description="Nombre en el locale efectivo, o null.")
    name_locale_id: str | None = Field(description="locale_id del nombre devuelto, o null.")
    name_locale_code: str | None = Field(description="Código del locale efectivo (en, es…).")
    name_is_fallback: bool = Field(description="true si el nombre vino de un locale de fallback.")


class Coverage(BaseModel):
    country_id: str = Field(description="País de la cobertura.")
    status: Literal["pending", "complete", "not_applicable"] = Field(description="Estado.")
    justification: str = Field(description="Justificación no vacía.")


class Pagination(BaseModel):
    limit: int
    offset: int
    total: int
    has_more: bool


class SubdivisionEnvelope(BaseModel):
    snapshot_version: int | None = Field(description="Snapshot vigente del catálogo.")
    data: Subdivision


class SubdivisionListEnvelope(BaseModel):
    snapshot_version: int | None = Field(description="Snapshot vigente, o null si vacío.")
    data: list[Subdivision]
    pagination: Pagination
    coverage: Coverage | None = Field(
        description="Cobertura del país filtrado, o null si no se filtró por country_id."
    )


class CoverageEnvelope(BaseModel):
    snapshot_version: int | None = Field(
        description="Snapshot vigente, o la versión histórica consultada si se indicó."
    )
    data: Coverage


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
    422: {"model": ErrorEnvelope, "description": "Parámetro inválido (distinto de 404)."}
}


def _subdivision(view: SubdivisionView) -> dict[str, Any]:
    record = view.record
    return {
        "subdivision_id": record.subdivision_id,
        "country_id": record.country_id,
        "country_alpha2": view.country_alpha2,
        "iso_code": record.iso_code,
        "category": record.category,
        "status": record.status,
        "valid_from": record.valid_from,
        "valid_to": record.valid_to,
        "successor_subdivision_ids": list(record.successor_subdivision_ids),
        "name": view.name,
        "name_locale_id": view.name_locale_id,
        "name_locale_code": view.name_locale_code,
        "name_is_fallback": view.name_is_fallback,
    }


def _coverage(view: CoverageView) -> dict[str, Any]:
    return {
        "country_id": view.country_id,
        "status": view.status,
        "justification": view.justification,
    }


def _error(status: int, snapshot_version: int | None, code: str, message: str) -> JSONResponse:
    body = {"snapshot_version": snapshot_version, "error": {"code": code, "message": message}}
    return JSONResponse(status_code=status, content=body)


def _lookup(result: Lookup[SubdivisionView]) -> Any:
    if result.status is LookupStatus.FOUND and result.item is not None:
        return {"snapshot_version": result.snapshot_version, "data": _subdivision(result.item)}
    if result.status is LookupStatus.INVALID:
        return _error(422, result.snapshot_version, result.error, result.detail)
    return _error(404, result.snapshot_version, result.error, result.detail)


def _listing(result: Listing) -> Any:
    if result.status is LookupStatus.INVALID or result.pagination is None:
        return _error(422, result.snapshot_version, result.error, result.detail)
    return {
        "snapshot_version": result.snapshot_version,
        "data": [_subdivision(item) for item in result.items],
        "pagination": {
            "limit": result.pagination.limit,
            "offset": result.pagination.offset,
            "total": result.pagination.total,
            "has_more": result.pagination.has_more,
        },
        "coverage": None if result.coverage is None else _coverage(result.coverage),
    }


def _coverage_lookup(result: Lookup[CoverageView]) -> Any:
    if result.status is LookupStatus.FOUND and result.item is not None:
        return {"snapshot_version": result.snapshot_version, "data": _coverage(result.item)}
    if result.status is LookupStatus.INVALID:
        return _error(422, result.snapshot_version, result.error, result.detail)
    return _error(404, result.snapshot_version, result.error, result.detail)


def create_api(reader: SubdivisionReader) -> FastAPI:
    app = FastAPI(
        title="gi-common-reference: administrative subdivisions",
        version="1.0.0",
        description=(
            "Catálogo global de subdivisiones administrativas principales ISO 3166-2, "
            "versionado y de solo lectura."
        ),
        docs_url=None,
        redoc_url=None,
        openapi_url=OPENAPI_URL,
        redirect_slashes=False,
    )
    router = APIRouter(prefix="/v1/subdivisions", tags=["subdivisions"])

    @router.get(
        "/resolve",
        operation_id="resolveSubdivisionByCode",
        summary="Resolver una subdivisión por su código ISO 3166-2 vigente",
        response_model=SubdivisionEnvelope,
        responses={**NOT_FOUND, **INVALID},
    )
    def resolve(
        code: str | None = Query(
            default=None, description="Código ISO 3166-2 completo, sin distinguir mayúsculas."
        ),
        locale_id: LocaleQuery = None,
    ) -> Any:
        """`code` ausente o mal formado es 422 `invalid_code` con el sobre estable."""
        return _lookup(resolve_subdivision(reader, code, locale_id))

    @router.get(
        "/coverage",
        operation_id="getSubdivisionCoverage",
        summary="Obtener la cobertura de subdivisiones de un país",
        response_model=CoverageEnvelope,
        responses={**NOT_FOUND, **INVALID},
    )
    def coverage(
        country_id: str | None = Query(default=None),
        snapshot_version: str | None = Query(
            default=None,
            description=("Versión histórica del catálogo a consultar; si se omite, la vigente."),
        ),
    ) -> Any:
        return _coverage_lookup(get_coverage(reader, country_id, snapshot_version))

    @router.get(
        "/{subdivision_id}",
        operation_id="getSubdivisionById",
        summary="Obtener una subdivisión por su subdivision_id, activa o retirada",
        response_model=SubdivisionEnvelope,
        responses={**NOT_FOUND, **INVALID},
    )
    def by_id(subdivision_id: str, locale_id: LocaleQuery = None) -> Any:
        return _lookup(get_subdivision(reader, subdivision_id, locale_id))

    @router.get(
        "",
        operation_id="listSubdivisions",
        summary="Listar o buscar subdivisiones administrativas",
        response_model=SubdivisionListEnvelope,
        responses=INVALID,
    )
    def listing(
        q: Annotated[
            str | None,
            Query(description="Texto de búsqueda por nombre, código o alias (sin acentos)."),
        ] = None,
        country_id: Annotated[
            str | None, Query(description="Filtra por país; con esto se informa su cobertura.")
        ] = None,
        locale_id: LocaleQuery = None,
        status: Annotated[
            str | None,
            Query(description="`active` (por defecto), `inactive` o `all`."),
        ] = None,
        category: Annotated[
            str | None, Query(description="Filtra por categoría administrativa.")
        ] = None,
        limit: Annotated[str | None, Query(description="Máximo de resultados (1..100).")] = None,
        offset: Annotated[str | None, Query(description="Desplazamiento (>= 0).")] = None,
    ) -> Any:
        return _listing(
            list_subdivisions(
                reader,
                q=q,
                country_id=country_id,
                locale_id=locale_id,
                status=status,
                category=category,
                limit=limit,
                offset=offset,
            )
        )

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
        unavailable_schema = {
            "description": "El catálogo no está disponible.",
            "content": {
                "application/json": {"schema": {"$ref": "#/components/schemas/ErrorEnvelope"}}
            },
        }
        for path, operations in schema["paths"].items():
            for operation in operations.values():
                operation["responses"]["503"] = unavailable_schema
                parameters = {p["name"]: p for p in operation.get("parameters", [])}
                if "status" in parameters:
                    parameters["status"]["schema"] = {
                        "type": "string",
                        "enum": list(STATUS_FILTERS),
                        "default": "active",
                    }
                if "limit" in parameters:
                    parameters["limit"]["schema"] = {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 100,
                        "default": 20,
                    }
                if "offset" in parameters:
                    parameters["offset"]["schema"] = {"type": "integer", "minimum": 0, "default": 0}
                for name in ("country_id", "locale_id"):
                    if name in parameters:
                        parameters[name]["schema"] = {"type": "string", "format": "uuid"}
                if path == "/v1/subdivisions/coverage" and "country_id" in parameters:
                    parameters["country_id"]["required"] = True
                    parameters["country_id"]["schema"] = {"type": "string", "format": "uuid"}
                if path == "/v1/subdivisions/resolve" and "code" in parameters:
                    parameters["code"]["required"] = True
                    parameters["code"]["schema"] = {
                        "type": "string",
                        "pattern": "^[A-Za-z]{2}-[A-Za-z0-9]{1,3}$",
                    }
                if path == "/v1/subdivisions/coverage" and "snapshot_version" in parameters:
                    parameters["snapshot_version"]["schema"] = {
                        "type": "integer",
                        "minimum": 1,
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
        code = {404: "not_found", 405: "method_not_allowed"}.get(error.status_code, "http_error")
        message = {404: "no encontrado", 405: "método no permitido"}.get(
            error.status_code, "error http"
        )
        return _error(error.status_code, None, code, message)

    @app.exception_handler(ReaderUnavailable)
    async def unavailable(request: Request, error: ReaderUnavailable) -> JSONResponse:
        logger.error("catálogo no disponible en %s %s: %s", request.method, request.url.path, error)
        return _error(503, None, "unavailable", "el catálogo no está disponible")

    @app.exception_handler(Exception)
    async def unexpected(request: Request, error: Exception) -> JSONResponse:
        logger.error("error interno en %s %s", request.method, request.url.path, exc_info=error)
        return _error(500, None, "internal_error", "error interno")

    return app
