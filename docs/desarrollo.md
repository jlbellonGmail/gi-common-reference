# Desarrollo y CI

Requisitos del entorno para correr la suite completa de `gi-common-reference`. Ninguno es opcional: si falta alguno, las pruebas que lo necesitan **fallan** con un mensaje que indica cómo provisionarlo. No se saltan.

## Requisitos

| Requisito | Para qué | Cómo provisionarlo |
|---|---|---|
| Python ≥ 3.12 | servicio y pruebas | entorno virtual propio |
| Docker en ejecución | `tests/integration` y `tests/contract` levantan `postgres:16-alpine` con testcontainers | Docker Desktop o un daemon Docker accesible; la imagen se descarga la primera vez |
| `node` en el PATH | el check `architecture` de AI-NATIVE y los comandos `sdd` / `hitl` | instalar Node.js |
| Release de AI-NATIVE en la caché local | `tests/contract/test_architecture_contract.py` y `test_module_contract.py` ejecutan el check `architecture` de la release fijada en `ai-native.lock.json` | ver más abajo |

`setuptools` (extra `dev`) es necesario para `tests/contract/test_installed_package.py`, que construye el wheel del proyecto sin red y ejecuta la CLI desde esa instalación.

`tests/unit` no usa ninguna fixture de base de datos, así que no necesita Docker, `node` ni la caché. `node` y la caché solo los exigen las dos pruebas de arquitectura de `tests/contract`.

### Release de AI-NATIVE (caché)

El check `architecture` se toma de la release que fija `ai-native.lock.json`, desde la caché local de AI-NATIVE: `$AI_NATIVE_CACHE`, o `~/.ai-native/cache` si la variable no existe. Es la misma caché que usa `node .ai-native/ai-native.mjs`. Se provisiona una vez, con el bootstrap de cualquier copia de esa release:

```text
node <release>/runtime/bootstrap/cli.mjs sync --project .
```

En CI, ese paso debe ejecutarse antes de `pytest` (y, si se cachea el directorio, la clave de caché debe incluir el `platform.digest` de `ai-native.lock.json`). Si la release no está, `pytest` falla con el digest que falta y esta instrucción.

## Instalación reproducible

`constraints.txt` fija las versiones validadas de todas las dependencias, directas y transitivas:

```text
python -m venv .venv
pip install -c constraints.txt -e ".[dev]"
```

`pyproject.toml` declara qué se necesita; `constraints.txt` declara con qué versiones se validó. Para actualizar dependencias, instalar sin `-c` en un entorno limpio, correr la verificación completa y regenerar el archivo con el comando de su cabecera. Los OpenAPI publicados (`contracts/locales-api.v1.openapi.json`, `contracts/regions-api.v1.openapi.json`, `contracts/countries-api.v1.openapi.json`, `contracts/currencies-api.v1.openapi.json`, `contracts/units-api.v1.openapi.json` y `contracts/subdivisions-api.v1.openapi.json`, generados con `python -m gi_common_reference.app`, `python -m gi_common_reference.app regions`, `python -m gi_common_reference.app countries`, `python -m gi_common_reference.app currencies`, `python -m gi_common_reference.app units` y `python -m gi_common_reference.app subdivisions`, con `PYTHONUTF8=1` en Windows) se comparan como JSON (igualdad semántica del documento parseado: el orden de las claves y el formato no importan) con los generados, así que una actualización de `fastapi` o `pydantic` puede exigir regenerarlos.

## Schemas de los snapshots: dos copias

Cada schema de snapshot existe en dos lugares, y deben ser equivalentes (`tests/contract/test_packaged_schema.py` y `tests/contract/test_region_snapshot_contract.py` lo verifican como JSON):

- `src/gi_common_reference/locales/infrastructure/locale-snapshot.v1.schema.json`: la copia que viaja dentro del paquete instalado; la CLI la carga con `importlib.resources`.
- `contracts/locale-snapshot.v1.schema.json`: la copia publicada para PREP.
- `src/gi_common_reference/regions/infrastructure/region-snapshot.v1.schema.json` y `contracts/region-snapshot.v1.schema.json`: lo mismo para regiones y subregiones (spec 002). La política de locales obligatorios (`required-locales.v1.json`) viaja solo en el paquete.
- `src/gi_common_reference/countries/infrastructure/country-snapshot.v1.schema.json` y `contracts/country-snapshot.v1.schema.json`: lo mismo para países (spec 003; `tests/contract/test_country_snapshot_contract.py` lo verifica). Countries tiene su propia política de locales obligatorios y un directorio de assets de bandera (`src/gi_common_reference/countries/assets/flags/`, versionado como `-text` en `.gitattributes`) que viaja en el wheel.

- `src/gi_common_reference/currencies/infrastructure/currency-snapshot.v1.schema.json` y `contracts/currency-snapshot.v1.schema.json`: lo mismo para monedas (spec 004; `tests/contract/currencies/test_currency_snapshot_contract.py` lo verifica). Currency tiene su propia política de locales obligatorios (`required-locales.v1.json`, `en` y `es`) y la migración 0004 exige la extensión `btree_gist`.

- `src/gi_common_reference/units/infrastructure/units-snapshot.v1.schema.json` y `contracts/units-snapshot.v1.schema.json`: lo mismo para unidades de medida (spec 005; `tests/contract/units/test_units_snapshot_contract.py` lo verifica). Units tiene su propia política de locales obligatorios (`required-locales.v1.json`, `en` y `es`) y empaqueta la tabla oficial UCUM (`ucum/ucum-essence.xml`, v2.2, **sin modificar**, UCUM License v1.1, `-text` en `.gitattributes`; la carga verifica su sha256). El ejemplo `contracts/units-snapshot.v1.example.json` se regenera desde `tests/fixtures/units.py` con `python -m tests.fixtures.units`.
- `src/gi_common_reference/subdivisions/infrastructure/subdivision-snapshot.v1.schema.json` y `contracts/subdivision-snapshot.v1.schema.json`: lo mismo para Administrative Subdivisions (spec 009; `tests/contract/test_subdivision_snapshot_contract.py` lo verifica). Subdivisions tiene su propia política de locales obligatorios (`required-locales.v1.json`, `en` y `es`) y su perfil de selección versionado (`selection-profile.v1.json`). El ejemplo `contracts/subdivision-snapshot.v1.example.json` se regenera desde `tests/fixtures/subdivisions.py` con `PYTHONUTF8=1 python -c "import json; from tests.fixtures.subdivisions import snapshot_v1; print(json.dumps(snapshot_v1(), indent=2, ensure_ascii=False))"`.

- `src/gi_common_reference/timezones/infrastructure/time-zones-snapshot.v1.schema.json` y `contracts/time-zones-snapshot.v1.schema.json`: lo mismo para zonas horarias (spec 010; `tests/contract/timezones/test_time_zones_snapshot_contract.py` lo verifica). El ejemplo `contracts/time-zones-snapshot.v1.example.json` es sintético y no productivo; se regenera con `python -m tests.fixtures.timezones`.

Al cambiar el schema, editar una y copiarla sobre la otra.

## Verificación

```text
pytest -q
ruff format --check . && ruff check .
mypy
node .ai-native/ai-native.mjs sdd validate 001-locales
node .ai-native/ai-native.mjs sdd validate 002-regions-subregions
node .ai-native/ai-native.mjs sdd validate 003-countries
node .ai-native/ai-native.mjs sdd validate 004-currency
node .ai-native/ai-native.mjs sdd validate 005-units-of-measure
node .ai-native/ai-native.mjs sdd validate 009-administrative-subdivisions
node .ai-native/ai-native.mjs sdd validate 010-time-zones
node .ai-native/ai-native.mjs hitl --base develop
```

Para desplegar y operar el servicio (roles, migraciones, API, incorporación), ver [`operacion.md`](operacion.md).

`pytest` ya incluye el guard de red (`--disable-socket`, solo `127.0.0.1`/`localhost`): ningún test sale a internet. Docker se usa por su socket local.

## Aceptación de 004-currency

AI-NATIVE v3.4.3 no expone un comando de Native Acceptance. Los criterios de la spec de Currency se ejecutan como pruebas de caja negra (CLI como subproceso, API real por HTTP y Postgres real, con un guard de red) y dejan evidencia reproducible:

```text
python tools/acceptance/currency_acceptance.py --base origin/develop
```

Requiere Docker y la rama base disponible. Detalle, alcance y lo que queda pendiente (el dataset real de PREP; `gi-dev`) en [`acceptance/currencies/README.md`](../acceptance/currencies/README.md). `pytest` incluye `tests/acceptance`.

## Aceptación de 005-units-of-measure

Igual que en 004 (sin comando de Native Acceptance en AI-NATIVE v3.4.3), los criterios de la spec se ejecutan como pruebas de caja negra (CLI como subproceso, API real por HTTP, Postgres real, guard de red) con evidencia reproducible:

```text
python tools/acceptance/units_acceptance.py --base origin/develop
```

Estado por criterio, lo diferido (dataset real de PREP) y lo pendiente para AI-NATIVE v4 en [`acceptance/units/README.md`](../acceptance/units/README.md).

## Aceptación local 010-time-zones (etapa Reference)

Datos sintéticos (no el catálogo mundial IANA) y contrato de entrega a PREP en
[`specs/010-time-zones/entrega-prep.md`](../specs/010-time-zones/entrega-prep.md):

```text
python tools/acceptance/time_zones_acceptance.py --base origin/develop
```

Ejecuta `tests/acceptance/test_time_zones_acceptance.py` y deja evidencia reproducible en
`acceptance/time-zones/evidence/` (carga CLI, consulta, búsqueda, selección, resolución de alias,
referencia desde un consumidor de prueba y lectura sin escritura). Ver
[`acceptance/time-zones/README.md`](../acceptance/time-zones/README.md).

## Aceptación transversal (001–006, 009 y 010 juntos) y grafo de dependencias

AI-NATIVE v4.0.1 tampoco expone comandos de Native Acceptance ni de Dependency Graph. La aceptación transversal ejecuta los siete catálogos juntos como caja negra (incluye Administrative Subdivisions, spec 009, y Time Zones, spec 010): base Postgres nueva, `alembic` por subproceso, cada catálogo incorporado con su CLI en el orden del grafo y la API real por HTTP, con guard de red:

```text
python tools/acceptance/cross_module_acceptance.py
```

Deja la evidencia en `acceptance/cross-module/evidence/` (ver [`acceptance/cross-module/README.md`](../acceptance/cross-module/README.md)). El grafo declarado está en [`dependency-graph.json`](dependency-graph.json) y lo verifica `test_02` contra las FKs reales, las specs, la cadena de migraciones, `architecture.json` y los imports. Para validar a mano: [`aceptacion-manual.md`](aceptacion-manual.md) (dataset con `python tools/acceptance/write_acceptance_dataset.py <dir>`).
