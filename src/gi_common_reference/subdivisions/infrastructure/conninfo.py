"""Validación de la cadena de conexión sin exponer credenciales."""

from psycopg.conninfo import conninfo_to_dict

from gi_common_reference.subdivisions.domain.errors import InvalidConnectionString


def validate_conninfo(conninfo: str) -> str:
    if not conninfo or not conninfo.strip():
        raise InvalidConnectionString()
    try:
        values = conninfo_to_dict(conninfo)
    except Exception:
        raise InvalidConnectionString() from None
    if not values.get("dbname") or not (values.get("host") or values.get("hostaddr")):
        raise InvalidConnectionString()
    return conninfo
