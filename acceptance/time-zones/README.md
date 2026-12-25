# Aceptación local de Time Zones (010, etapa Reference)

Datos **sintéticos y no productivos** (`tests/fixtures/timezones.py`). No se descargó ni importó
el catálogo mundial de IANA.

Reproducir (Docker en ejecución, desde la raíz de la rama):

```text
python tools/acceptance/time_zones_acceptance.py --base origin/develop
```

Cubre el recorrido local `carga de fixture → consulta por ID → búsqueda y selección → resolución de
alias → referencia desde un consumidor de prueba con FK`, más lectura de solo escritura denegada y
compatibilidad del motor `python-zoneinfo`.

Pendiente (no forma parte de esta ejecución): importación del catálogo mundial (E3/E4), aceptación
integrada con PREP y módulos consumidores reales de Agendas, Pagos y Vigencia.
