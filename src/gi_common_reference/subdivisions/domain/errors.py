"""Errores de configuración y persistencia seguros para la CLI (sin credenciales)."""


class SchemaLoadError(RuntimeError):
    """Un recurso empaquetado (schema, política o perfil) no se pudo cargar."""


class InvalidConnectionString(ValueError):
    """La cadena de conexión no es válida; nunca se reproduce en el mensaje."""

    def __init__(self) -> None:
        super().__init__("la cadena de conexión no es válida (no se muestra por seguridad)")


class PersistenceError(Exception):
    """Falló la base de datos; el mensaje solo identifica tipo y SQLSTATE."""


class ConstraintRejected(Exception):
    """La base rechazó el estado final por una constraint: es un rechazo, no una falla."""

    def __init__(self, constraint: str | None, sqlstate: str | None, foreign: bool) -> None:
        super().__init__(f"constraint {constraint or '(sin nombre)'} (SQLSTATE {sqlstate})")
        self.constraint, self.sqlstate, self.foreign = constraint, sqlstate, foreign


def describe_error(error: BaseException) -> str:
    sqlstate = getattr(error, "sqlstate", None)
    name = type(error).__name__
    return f"{name} (SQLSTATE {sqlstate})" if isinstance(sqlstate, str) else name
