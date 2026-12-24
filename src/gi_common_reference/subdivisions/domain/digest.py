"""Digest de contenido del snapshot de Subdivisions: mismas reglas que Locale (001).

Copia canónica dentro del módulo para no importar `locales` (RNF-6). Una prueba de contrato
comprueba paridad con los vectores publicados de `locale-snapshot.v1`.
"""

import hashlib
import json
from collections.abc import Mapping
from typing import Any

DIGEST_PREFIX = "sha256:"
CONTENT_DIGEST_FIELD = "content_digest"


class CanonicalizationError(ValueError):
    """El documento no tiene representación canónica."""


def canonical_json(value: Any) -> bytes:
    return _canonical(value).encode("utf-8")


def content_digest(document: Mapping[str, Any]) -> str:
    body = {key: value for key, value in document.items() if key != CONTENT_DIGEST_FIELD}
    return DIGEST_PREFIX + hashlib.sha256(canonical_json(body)).hexdigest()


def content_digest_matches(document: Mapping[str, Any]) -> bool:
    declared = document.get(CONTENT_DIGEST_FIELD)
    try:
        return isinstance(declared, str) and declared == content_digest(document)
    except CanonicalizationError:
        return False


def _canonical(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str):
        return _string(value)
    if isinstance(value, list):
        return "[" + ",".join(_canonical(item) for item in value) + "]"
    if isinstance(value, dict):
        for key in value:
            if not isinstance(key, str):
                raise CanonicalizationError(f"clave que no es string: {key!r}")
        items = (f"{_string(key)}:{_canonical(value[key])}" for key in sorted(value))
        return "{" + ",".join(items) + "}"
    raise CanonicalizationError(f"valor no admitido en el JSON canónico: {type(value).__name__}")


def _string(value: str) -> str:
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as error:
        raise CanonicalizationError("string con sustitutos Unicode sin par") from error
    return json.dumps(value, ensure_ascii=False)
