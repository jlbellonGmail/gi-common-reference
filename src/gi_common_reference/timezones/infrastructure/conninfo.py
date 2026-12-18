"""Validación de la cadena de conexión sin reproducirla en ningún error."""

import psycopg
from psycopg.conninfo import conninfo_to_dict

from gi_common_reference.timezones.domain.errors import InvalidConnectionString


def validate_conninfo(conninfo: str) -> str:
    """Devuelve `conninfo` si libpq la entiende; si no, `InvalidConnectionString` sin su texto."""
    try:
        conninfo_to_dict(conninfo)
    except psycopg.ProgrammingError:
        raise InvalidConnectionString() from None
    return conninfo
