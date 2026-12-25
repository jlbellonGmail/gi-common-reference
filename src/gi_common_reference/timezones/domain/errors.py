"""Errores del catálogo Time Zones cuyo mensaje es seguro de mostrar."""


class SchemaLoadError(RuntimeError):
    """El schema del snapshot que viaja con el paquete no se pudo cargar."""


class InvalidConnectionString(ValueError):
    """La cadena de conexión no es válida; nunca se reproduce en el mensaje."""

    def __init__(self) -> None:
        super().__init__("la cadena de conexión no es válida (no se muestra por seguridad)")


class PersistenceError(Exception):
    """Falló la base de datos; el mensaje solo identifica el tipo de error y su SQLSTATE."""


class ConstraintRejected(Exception):
    """La base rechazó el estado final por una constraint: es un rechazo, no una falla."""

    def __init__(self, constraint: str | None, sqlstate: str | None) -> None:
        super().__init__(f"constraint {constraint or '(sin nombre)'} (SQLSTATE {sqlstate})")
        self.constraint, self.sqlstate = constraint, sqlstate


def describe_error(error: BaseException) -> str:
    """Tipo de la excepción y, si el driver lo informa, su SQLSTATE; nunca el texto original."""
    sqlstate = getattr(error, "sqlstate", None)
    name = type(error).__name__
    return f"{name} (SQLSTATE {sqlstate})" if isinstance(sqlstate, str) else name
