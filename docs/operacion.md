# Operación

Runbook mínimo para desplegar y operar los catálogos de locales (spec 001), de regiones y subregiones UN M49 (spec 002) y de países (spec 003). Para el entorno de desarrollo y las verificaciones, ver [`desarrollo.md`](desarrollo.md).

Los bloques `sql` que empiezan con `-- runbook:<nombre>` los ejecuta `tests/integration/test_runbook.py` contra un Postgres real: lo que se documenta aquí es lo que se probó.

## Roles y variables de entorno

Cada proceso usa su propio rol y su propia variable. Ninguna URL se versiona ni se escribe en logs.

| Quién | Variable | Rol de base de datos | Privilegios |
|---|---|---|---|
| Migraciones (`alembic`) | `REFERENCE_MIGRATION_DATABASE_URL` | dueño del schema `reference` (administrador) | crear schema y tablas |
| API de lectura | `REFERENCE_READER_DATABASE_URL` | `reference_reader` | solo `SELECT` |
| CLI de incorporación | `REFERENCE_DATABASE_URL` | `reference_loader` | `INSERT` en snapshots y locales, `UPDATE` solo de `status`, `iana_deprecated` y `replacement_locale_id`, `INSERT`/`DELETE` en alias; en regiones y subregiones, `INSERT` y `UPDATE` solo de las columnas mutables (código, `status`, reemplazo, Region padre y nombre), nunca `DELETE`; en países, `INSERT` y `UPDATE` solo de las columnas mutables (códigos, clasificación, `calling_code`, `status`, reemplazo, versiones, nombres y bandera), nunca `DELETE`; en Administrative Subdivisions, `INSERT` y `UPDATE` solo de las columnas mutables (código, categoría, `status`, vigencia, sucesores, versiones, nombres, alias y cobertura), nunca `DELETE` ni cambio de `country_id`/identidad |

Formato de las URLs: `postgresql://usuario:contraseña@host:5432/base`. Ni `anon`, `authenticated` ni `public` reciben ningún privilegio sobre `reference`.

## 1. Crear los roles

Lo ejecuta un administrador de la base compartida, **antes** de migrar. Reemplazar las contraseñas por secretos reales (gestor de secretos, nunca el repositorio).

```sql
-- runbook:roles
CREATE ROLE reference_reader LOGIN PASSWORD 'CAMBIAR_READER';
CREATE ROLE reference_loader LOGIN PASSWORD 'CAMBIAR_LOADER';
```

## 2. Aplicar la migración

Desde la raíz del repositorio, con el rol dueño del schema:

```text
REFERENCE_MIGRATION_DATABASE_URL=postgresql://dueño:...@host/base alembic upgrade head
```

Si la conexión falla, el error muestra solo el tipo y, si el servidor lo informó, el SQLSTATE (`no se pudo conectar para migrar … : OperationalError`), nunca el texto del driver ni la URL; para diagnosticarla, reproducirla con `psql`. Los errores de las propias migraciones (SQL, constraints) sí se muestran completos.

La migración crea el schema `reference`, las tablas, los constraints y los triggers (incluida la protección contra `UPDATE`, `DELETE` y `TRUNCATE` del historial), y otorga los permisos a `reference_reader` y `reference_loader` **solo si esos roles existen en ese momento**.

`alembic upgrade head` aplica también la migración 0002 (regiones y subregiones: tablas, constraints diferidas, triggers de inmutabilidad y los mismos permisos condicionales) y la migración 0003 (países: tablas `country_snapshot`, `country`, `country_locale`, `country_flag` y `country_recoding`, unicidad entre `active` diferida, FK compuesta hacia la Subregion de 002, trigger que exige la traza de recodificación y los mismos permisos condicionales) y la migración 0004 (monedas: tablas `currency_snapshot`, `currency`, `currency_locale` y `country_currency`, la extensión `btree_gist`, la exclusión temporal por par país–moneda, los triggers de reemplazo, de historia inmutable y de coherencia con Country/Currency `inactive`, la vista `country_currency_integrity_violation` y los mismos permisos condicionales) y la migración 0005 (unidades de medida: tablas `unit_snapshot`, `quantity_kind`, `unit`, `quantity_kind_unit`, `quantity_kind_locale` y `unit_locale`, las funciones de forma canónica de factores y desplazamientos, la FK compuesta diferida hacia la unidad de referencia de cada magnitud, el constraint trigger diferido `uom_check_kind`, el trigger de desplazamiento nulo en magnitudes `linear`, la inmutabilidad de identidades y códigos y los mismos permisos condicionales; no requiere extensiones); la migración 0006 (Administrative Subdivisions: tablas `subdivision_snapshot`, `subdivision`, `subdivision_locale`, `subdivision_alias`, `subdivision_coverage` y `subdivision_recoding`, índice de búsqueda denormalizado en `subdivision` mantenido por la incorporación, exclusiones diferidas de código activo y de solapamiento temporal, coherencia de prefijo con Countries, sucesores 0..N, recodificación obligatoria, inmutabilidad de historia y los mismos permisos condicionales; usa `btree_gist`, ya instalada por 0004); y la migración 0007 (zonas horarias: tablas `timezone_snapshot`, `timezone`, `timezone_alias`, `country_timezone` y `timezone_locale`, índices únicos case-insensitive, triggers de inmutabilidad y disjunción de nombres canónicos/alias, FK a Locale y Countries y los mismos permisos condicionales).

### Si los roles se crearon después de migrar

Los permisos no se aplican retroactivamente. Ejecutar, con el rol dueño del schema:

```sql
-- runbook:grants
GRANT USAGE ON SCHEMA reference TO reference_reader;
GRANT SELECT ON reference.locale_snapshot, reference.locale, reference.locale_alias
    TO reference_reader;

GRANT USAGE ON SCHEMA reference TO reference_loader;
GRANT SELECT ON reference.locale_snapshot, reference.locale, reference.locale_alias
    TO reference_loader;
GRANT INSERT ON reference.locale_snapshot TO reference_loader;
GRANT INSERT ON reference.locale TO reference_loader;
GRANT UPDATE (status, iana_deprecated, replacement_locale_id) ON reference.locale
    TO reference_loader;
GRANT INSERT, DELETE ON reference.locale_alias TO reference_loader;

-- Regiones y subregiones (migración 0002).
GRANT SELECT ON reference.region_snapshot, reference.region, reference.subregion,
    reference.region_locale, reference.subregion_locale, reference.subregion_reclassification,
    reference.region_recoding, reference.subregion_recoding TO reference_reader;
GRANT SELECT, INSERT ON reference.region_snapshot, reference.region, reference.subregion,
    reference.region_locale, reference.subregion_locale, reference.subregion_reclassification,
    reference.region_recoding, reference.subregion_recoding TO reference_loader;
GRANT UPDATE (code, code_snapshot_version, status, replacement_region_id) ON reference.region
    TO reference_loader;
GRANT UPDATE (region_id, code, code_snapshot_version, status, replacement_subregion_id)
    ON reference.subregion TO reference_loader;
GRANT UPDATE (name) ON reference.region_locale, reference.subregion_locale TO reference_loader;

-- Países (migración 0003).
GRANT SELECT ON reference.country_snapshot, reference.country, reference.country_locale,
    reference.country_flag, reference.country_recoding TO reference_reader;
GRANT SELECT, INSERT ON reference.country_snapshot, reference.country, reference.country_locale,
    reference.country_flag, reference.country_recoding TO reference_loader;
GRANT UPDATE (alpha2, alpha3, numeric_code, codes_snapshot_version, region_id, subregion_id,
    calling_code, status, replacement_country_ids, last_changed_snapshot_version)
    ON reference.country TO reference_loader;
GRANT UPDATE (name, official_name) ON reference.country_locale TO reference_loader;
GRANT UPDATE (asset_path, sha256, exception_reason, snapshot_version)
    ON reference.country_flag TO reference_loader;

-- Monedas (migración 0004).
GRANT SELECT ON reference.currency_snapshot, reference.currency, reference.currency_locale,
    reference.country_currency, reference.country_currency_integrity_violation
    TO reference_reader;
GRANT SELECT, INSERT ON reference.currency_snapshot, reference.currency,
    reference.currency_locale, reference.country_currency TO reference_loader;
GRANT SELECT ON reference.country_currency_integrity_violation TO reference_loader;
GRANT UPDATE (minor_units, fund_code, status, replacement_currency_ids,
    last_changed_snapshot_version) ON reference.currency TO reference_loader;
GRANT UPDATE (name) ON reference.currency_locale TO reference_loader;
GRANT UPDATE (status, valid_from, valid_to, last_changed_snapshot_version)
    ON reference.country_currency TO reference_loader;

-- Unidades de medida (migración 0005).
GRANT SELECT ON reference.unit_snapshot, reference.quantity_kind, reference.unit,
    reference.quantity_kind_unit, reference.quantity_kind_locale, reference.unit_locale
    TO reference_reader;
GRANT SELECT, INSERT ON reference.unit_snapshot, reference.quantity_kind, reference.unit,
    reference.quantity_kind_unit, reference.quantity_kind_locale, reference.unit_locale
    TO reference_loader;
GRANT UPDATE (status, last_changed_snapshot_version) ON reference.quantity_kind
    TO reference_loader;
GRANT UPDATE (ucum_code, unece_code, symbol, status, last_changed_snapshot_version)
    ON reference.unit TO reference_loader;
GRANT UPDATE (factor, "offset", status, last_changed_snapshot_version)
    ON reference.quantity_kind_unit TO reference_loader;
GRANT UPDATE (name) ON reference.quantity_kind_locale TO reference_loader;
GRANT UPDATE (name, plural) ON reference.unit_locale TO reference_loader;

-- Administrative Subdivisions (migración 0006).
GRANT SELECT ON reference.subdivision_snapshot, reference.subdivision,
    reference.subdivision_locale, reference.subdivision_alias, reference.subdivision_coverage,
    reference.subdivision_recoding TO reference_reader;
GRANT SELECT, INSERT ON reference.subdivision_snapshot, reference.subdivision,
    reference.subdivision_locale, reference.subdivision_alias, reference.subdivision_coverage,
    reference.subdivision_recoding TO reference_loader;
GRANT UPDATE (iso_code, category, status, valid_from, valid_to,
    successor_subdivision_ids, names_text, aliases_text, sort_names,
    codes_snapshot_version, last_changed_snapshot_version)
    ON reference.subdivision TO reference_loader;
GRANT UPDATE (name, name_normalized) ON reference.subdivision_locale TO reference_loader;
GRANT UPDATE (alias) ON reference.subdivision_alias TO reference_loader;

-- Zonas horarias (migración 0007).
GRANT SELECT ON reference.timezone_snapshot, reference.timezone, reference.timezone_alias,
    reference.country_timezone, reference.timezone_locale TO reference_reader;
GRANT SELECT, INSERT ON reference.timezone_snapshot, reference.timezone TO reference_loader;
GRANT SELECT, INSERT ON reference.timezone_alias TO reference_loader;
GRANT SELECT, INSERT, DELETE ON reference.country_timezone, reference.timezone_locale
    TO reference_loader;
GRANT UPDATE (iana_name, status, last_changed_snapshot_version)
    ON reference.timezone TO reference_loader;
```

### Verificar los permisos

```sql
-- runbook:verify
SELECT
    has_table_privilege('reference_reader', 'reference.locale', 'SELECT') AS reader_select,
    has_table_privilege('reference_reader', 'reference.locale', 'INSERT') AS reader_insert,
    has_table_privilege('reference_loader', 'reference.locale', 'INSERT') AS loader_insert,
    has_table_privilege('reference_loader', 'reference.locale', 'DELETE') AS loader_delete,
    has_schema_privilege('public', 'reference', 'USAGE') AS public_usage;
```

Resultado esperado: `true, false, true, false, false`.

### Supabase

El schema `reference` **no** debe figurar en los schemas expuestos por PostgREST (Settings → API → Exposed schemas). Revisarlo en cada entorno: ningún test del repositorio lo puede comprobar.

### Rollback

Antes de que exista un consumidor: `REFERENCE_MIGRATION_DATABASE_URL=... alembic downgrade 0006` elimina solo las tablas, funciones y triggers de zonas horarias (migración 0007); `REFERENCE_MIGRATION_DATABASE_URL=... alembic downgrade 0005` elimina además las tablas, funciones y triggers de Administrative Subdivisions (0006); `alembic downgrade 0004` elimina además las de unidades (0005); `alembic downgrade 0003` elimina las de monedas (0004; la extensión `btree_gist` no se elimina porque otros objetos pueden usarla); `alembic downgrade 0002` elimina solo las tablas y funciones de países (0003); `alembic downgrade 0001` elimina además las de regiones y subregiones (0002); `REFERENCE_MIGRATION_DATABASE_URL=... alembic downgrade base` elimina todas las tablas y funciones (el schema `reference` y su tabla `alembic_version` quedan). Con consumidores no hay rollback de datos: los snapshots son inmutables y se corrige hacia adelante con una `snapshot_version` nueva.

## 3. Arrancar la API

```text
REFERENCE_READER_DATABASE_URL=postgresql://reference_reader:...@host/base \
    uvicorn --factory gi_common_reference.app:app_from_environment --host 0.0.0.0 --port 8000
```

Sin `REFERENCE_READER_DATABASE_URL` el proceso no arranca; con una cadena de conexión mal formada tampoco, y el error no la reproduce. La API solo expone lecturas `GET`:

- Locale: `GET /v1/locales`, `GET /v1/locales/{locale_id}` y `GET /v1/locales/by-code/{code}`; contrato en `contracts/locales-api.v1.openapi.json` (servido en `/v1/openapi.json`).
- Regiones y subregiones: `GET /v1/regions`, `GET /v1/regions/{region_id}`, `GET /v1/regions/by-code/{code}`, `GET /v1/subregions`, `GET /v1/subregions/{subregion_id}` y `GET /v1/subregions/by-code/{code}`, todas con `locale_id` opcional para el nombre (sin fallback); contrato en `contracts/regions-api.v1.openapi.json` (servido en `/v1/openapi/regions.json`).

- Países: `GET /v1/countries` (por defecto solo `active`; `status=all` incluye `inactive`; filtros `region_id` y `subregion_id`), `GET /v1/countries/{country_id}`, `GET /v1/countries/by-alpha2/{code}`, `GET /v1/countries/by-alpha3/{code}`, `GET /v1/countries/by-numeric/{code}` y `GET /v1/countries/{country_id}/flag` (SVG, `image/svg+xml`); `locale_id` opcional para `name` y `official_name` (sin fallback); contrato en `contracts/countries-api.v1.openapi.json` (servido en `/v1/openapi/countries.json`). Los consumidores persisten `country_id`; los códigos son claves de resolución.

- Monedas: `GET /v1/currencies` (por defecto solo `active`; `include_inactive`, `exclude_funds`), `GET /v1/currencies/{currency_id}`, `GET /v1/currencies/by-code/{code}` (sin distinguir mayúsculas), `GET /v1/currencies/{currency_id}/validation` (`active`, `inactive` o `not_found`), `GET /v1/currencies/by-country/{country_id}` (monedas del país en `as_of`, por defecto el día UTC de la consulta; `GET /v1/currencies/by-country/{country_id}/history` sin filtrar por fecha), `GET /v1/currencies/{currency_id}/countries` y `GET /v1/currencies/{currency_id}/countries/history`, y `GET /v1/currencies/version`; `locale_id` opcional para `name` (sin fallback); contrato en `contracts/currencies-api.v1.openapi.json` (servido en `/v1/openapi/currencies.json`). Los consumidores persisten `currency_id`; el código alfabético es una clave de resolución y la búsqueda por código numérico no existe en v1. Los resultados se distinguen: 200 (`status` `active` o `inactive`), 404 no encontrado, 422 entrada inválida y 503 error técnico. `as_of` es la fecha de referencia `YYYY-MM-DD`; un consumidor sensible a la fecha debe indicarla.

- Zonas horarias: `GET /v1/time-zones` (búsqueda `q`, filtro `country_id`, `locale_id`, paginación `limit`/`offset`, orden determinista), `GET /v1/time-zones/{timezone_id}`, `GET /v1/time-zones/resolve/{identifier}` (nombre IANA o alias; distingue `identifier` recibido y destino), `GET /v1/time-zones/by-country/{country_id}` y `GET /v1/time-zones/version` (metadatos de publicación y compatibilidad con `python-zoneinfo`); contrato en `contracts/time-zones-api.v1.openapi.json` (servido en `/v1/openapi/time-zones.json`). Solo lectura; sin offsets ni DST persistidos.

- Unidades de medida: `GET /v1/quantity-kinds` (por defecto solo `active`; `include_inactive`, `code`), `GET /v1/quantity-kinds/{quantity_kind_id}`, `GET /v1/units` (por defecto solo `active`; filtros `quantity_kind_id`, `ucum_code` exacto y sensible a mayúsculas, `unece_code`, `include_inactive`), `GET /v1/units/{unit_id}`, `GET /v1/units/version` y `POST /v1/conversions` (cálculo sin efectos persistentes: `{quantity_kind_id, value, from_unit_id, to_unit_id, catalog_version?}`, `value` como texto decimal; responde `{result, exact, unit_id, quantity_kind_id, catalog_version}`); `locale_id` opcional para `name`/`plural` (sin fallback); contrato en `contracts/units-api.v1.openapi.json` (servido en `/v1/openapi/units.json`). Los rechazos de conversión son 422 con un código estable (`quantity_kind_required`, `incompatible_units`, `inactive_unit`, `catalog_version_not_available`, `result_not_representable`…); 503 es error técnico. Sin `catalog_version` la conversión usa la versión vigente; con ella, las definiciones conservadas de esa versión (reproducible).

Un mismo proceso sirve las siete APIs con la misma URL de `reference_reader`.

- Administrative Subdivisions: `GET /v1/subdivisions` (búsqueda/autocompletado por nombre/código/alias con `q`, filtro `country_id`, `locale_id` con fallback `solicitado → en → es`, `status`, `category`, paginación `limit`/`offset`), `GET /v1/subdivisions/{subdivision_id}`, `GET /v1/subdivisions/resolve?code=...` y `GET /v1/subdivisions/coverage?country_id=...`; contrato en `contracts/subdivisions-api.v1.openapi.json` (servido en `/v1/openapi/subdivisions.json`). Los consumidores persisten `subdivision_id`; el código ISO es clave de resolución. Los retirados se excluyen por defecto de listados/sugerencias y siguen resolubles por identidad o código.

Respuestas de error: `503` si la base no responde y `500` ante un fallo inesperado. Al cliente solo llega un mensaje genérico; la causa queda en el log del proceso (loggers `gi_common_reference.locales.interfaces.http`, `gi_common_reference.regions.interfaces.http` y `gi_common_reference.countries.interfaces.http`, `gi_common_reference.currencies.interfaces.http`, `gi_common_reference.units.interfaces.http`, `gi_common_reference.subdivisions.interfaces.http` y `gi_common_reference.timezones.interfaces.http`, nivel `ERROR`). `uvicorn` solo configura sus propios loggers: si el proceso no configura logging, Python igual escribe estos errores por `stderr`, pero sin fecha ni formato; para un log estructurado hay que pasar `--log-config` a `uvicorn` o configurar `logging` en el despliegue. El 503 registra solo el tipo de error y su SQLSTATE; el 500, el traceback completo.

## 4. Incorporar un snapshot de locales

El snapshot lo produce PREP (`gi-common-reference-prep`) según `contracts/locale-snapshot.v1.schema.json`. Se incorpora con el rol `reference_loader`:

```text
REFERENCE_DATABASE_URL=postgresql://reference_loader:...@host/base \
    python -m gi_common_reference.locales.interfaces.cli incorporate ruta/al/snapshot.json
```

| Código de salida | Significado |
|---|---|
| 0 | `INCORPORADO` o `NO-OP` (el snapshot ya estaba incorporado) |
| 1 | `RECHAZADO`: el snapshot es inválido; se listan las violaciones y la base queda intacta |
| 2 | error operativo: variable ausente, archivo ilegible, instalación incompleta o falla de base de datos |

Cada incorporación es atómica: o se aplica completa o no cambia nada. Para los errores de base de datos la CLI imprime solo el tipo de error y, si el servidor lo informó, su SQLSTATE, nunca el texto del driver ni la cadena de conexión: un fallo de conexión o de autenticación se ve como `OperationalError` (sin SQLSTATE) y un error de una consulta como `UndefinedTable (SQLSTATE 42P01)`. Para diagnosticar una conexión, reproducirla con `psql` y la misma URL.

## 5. Incorporar un snapshot de regiones y subregiones

El snapshot lo produce PREP según `contracts/region-snapshot.v1.schema.json` (ejemplo en `contracts/region-snapshot.v1.example.json`). Requisitos: la migración 0002 aplicada y un snapshot de Locale ya incorporado que contenga, `active`, los locales obligatorios de `required-locales.v1.json` (`en` y `es`, por `locale_id`). Se incorpora con el rol `reference_loader`:

```text
REFERENCE_DATABASE_URL=postgresql://reference_loader:...@host/base     python -m gi_common_reference.regions.interfaces.cli incorporate ruta/al/regions.json
```

Los códigos de salida son los mismos de la sección 4 (0 `INCORPORADO` o `NO-OP`, 1 `RECHAZADO`, 2 error operativo). La incorporación es atómica, toma su propio lock y bloquea mientras tanto la incorporación de Locale, contra la que valida los nombres. Un snapshot que cambie la Region de una Subregion referenciada por otro catálogo con un par (`region_id`, `subregion_id`) que quedaría incoherente se rechaza como `RF-35` con el nombre de la constraint violada; ese cambio se incorpora en la misma transacción que el snapshot del catálogo dependiente.

## 6. Consultar la trazabilidad de regiones y subregiones

Cada snapshot incorporado conserva su artefacto, la versión de Locale contra la que se validaron sus nombres y la versión de la política de locales obligatorios:

```sql
-- runbook:regions_snapshots
SELECT snapshot_version, content_digest, locale_snapshot_version, required_locales_version,
    provenance, incorporated_at
FROM reference.region_snapshot ORDER BY snapshot_version;
```

Reclasificaciones (cambio de Region padre con el mismo id y código):

```sql
-- runbook:regions_reclassifications
SELECT subregion_id, previous_region_id, new_region_id, snapshot_version
FROM reference.subregion_reclassification ORDER BY snapshot_version, subregion_id;
```

Recodificaciones (mismo id, otro código vigente), con la referencia de provenance que las justifica:

```sql
-- runbook:regions_recodings
SELECT 'region' AS entity_type, region_id AS entity_id, previous_code, new_code,
    snapshot_version, provenance
FROM reference.region_recoding
UNION ALL
SELECT 'subregion', subregion_id, previous_code, new_code, snapshot_version, provenance
FROM reference.subregion_recoding
ORDER BY snapshot_version, entity_type, entity_id;
```

Estas tablas, como el resto del schema `reference`, no son un contrato para los consumidores: los módulos consumidores usan la API.

## 7. Incorporar un snapshot de países

El snapshot lo produce PREP según `contracts/country-snapshot.v1.schema.json` (ejemplo sintético y **no productivo** en `contracts/country-snapshot.v1.example.json`). Requisitos:

- la migración 0003 aplicada;
- un snapshot de Locale ya incorporado que contenga, `active`, los locales obligatorios de Countries (`required-locales.v1.json` del paquete: `en` y `es`, por `locale_id`);
- un snapshot de Regions incorporado, igual o posterior a la versión que el snapshot de países declara en `region_snapshot_version`;
- el asset SVG de cada bandera que el snapshot referencia, ya presente en el paquete desplegado (ver "Banderas").

Se incorpora con el rol `reference_loader`:

```text
REFERENCE_DATABASE_URL=postgresql://reference_loader:...@host/base \
    python -m gi_common_reference.countries.interfaces.cli incorporate ruta/al/countries.json
```

Antes de aprobar un snapshot se revisa qué cambiaría respecto del catálogo aplicado. Solo lee: no escribe ni toma el lock exclusivo, y no verifica los assets de bandera (eso ocurre al incorporar):

```text
REFERENCE_DATABASE_URL=postgresql://reference_loader:...@host/base \
    python -m gi_common_reference.countries.interfaces.cli diff ruta/al/countries.json
```

Lista altas, cambios de códigos, de clasificación, de atributos, de estado, de nombres y de bandera; si el snapshot sería rechazado, lista las violaciones.

Los códigos de salida son los de la sección 4 (0 `INCORPORADO`, `NO-OP` o diff calculado; 1 `RECHAZADO`; 2 error operativo). La incorporación es atómica y toma su propio lock exclusivo más locks compartidos sobre los de Locale y Regions: mientras dura, ninguno de los dos cambia el catálogo contra el que se valida. Reglas que conviene conocer:

- El snapshot es el catálogo completo: omitir un país, un nombre o una bandera publicados se rechaza; un retiro es `status = inactive`.
- El reemplazo es **0..N** (`replacement_country_ids`): un país `inactive` declara todos sus sucesores (tres en una división como AN → CW, SX y BQ, uno en una fusión, ninguno si la fuente no declara sucesión). El orden en el snapshot no importa: se guarda y se devuelve ascendente por `country_id`. Un `active` no tiene reemplazos; un repetido, un `null`, un sucesor inexistente o un ciclo se rechazan.
- Los códigos `alpha2`, `alpha3` y `numeric_code` forman una tripleta: solo cambian con una recodificación declarada (con referencia de provenance), que conserva el `country_id`. Reutilizar un código vigente o histórico de otro país exige declarar la reasignación.
- Una versión de Regions o una clasificación `inactive` en un país `active` se rechaza (`RF-48`). Una reclasificación de Regions que deje incoherente a un país la rechaza Regions (`RF-35` de 002): hasta que exista un procedimiento de incorporación conjunta, esa reclasificación queda bloqueada.
- Una constraint de la base violada al final de la transacción es un rechazo (salida 1) con el nombre de la constraint, no un error operativo.

### Banderas

Las banderas son archivos SVG del repositorio, en `src/gi_common_reference/countries/assets/flags/` (viajan dentro del paquete instalado como package-data). El snapshot las referencia por `asset_path` relativo, `sha256` de los bytes exactos del archivo (por eso los `.svg` se versionan sin conversión de fin de línea) y `media_type` `image/svg+xml`; un país `active` sin bandera declara una excepción con motivo. Al incorporar se verifica que cada asset exista, que la suma coincida y que el SVG esté bien formado y sin partes activas (sin DTD ni entidades, `script`, `foreignObject`, elementos embebidos, animación SMIL, manejadores `on*` ni referencias que no sean `#id`; hasta 512 KiB). Al servirlo (`GET /v1/countries/{country_id}/flag`) se vuelve a verificar la suma y se devuelve con `ETag` igual a ella. Para agregar o cambiar una bandera: agregar el archivo al directorio, desplegar el paquete y recién entonces incorporar el snapshot que lo referencia. El directorio trae las 249 banderas del release PREP v1.0.0.

## 8. Consultar la trazabilidad de países

Cada snapshot incorporado conserva su artefacto, la versión de Locale contra la que se validaron los nombres, la versión de Regions que declaró y la vigente al incorporarlo, y la versión de la política de locales obligatorios:

```sql
-- runbook:countries_snapshots
SELECT snapshot_version, content_digest, locale_snapshot_version, region_snapshot_version,
    region_current_snapshot_version, required_locales_version, provenance, incorporated_at
FROM reference.country_snapshot ORDER BY snapshot_version;
```

Recodificaciones (mismo `country_id`, otra tripleta ISO), con la referencia de provenance que las justifica:

```sql
-- runbook:countries_recodings
SELECT country_id, snapshot_version, previous_alpha2, previous_alpha3, previous_numeric_code,
    new_alpha2, new_alpha3, new_numeric_code, provenance
FROM reference.country_recoding ORDER BY snapshot_version, country_id;
```

Versiones por país: el snapshot que lo introdujo, el que le dio sus códigos vigentes y el último que cambió su contenido (códigos, clasificación, estado, nombres o bandera):

```sql
-- runbook:countries_versions
SELECT country_id, alpha2, status, first_snapshot_version, codes_snapshot_version,
    last_changed_snapshot_version
FROM reference.country ORDER BY alpha2, country_id;
```

Estas tablas, como el resto del schema `reference`, no son un contrato para los consumidores: los módulos consumidores usan la API y persisten `country_id`.

## 9. Incorporar un snapshot de monedas

El snapshot lo produce PREP según `contracts/currency-snapshot.v1.schema.json` (ejemplo sintético y **no productivo** en `contracts/currency-snapshot.v1.example.json`). Requisitos:

- la migración 0004 aplicada. Crea la extensión `btree_gist` (exclusión temporal por par país–moneda): si el rol dueño no puede crearla, un administrador debe ejecutar antes `CREATE EXTENSION IF NOT EXISTS btree_gist;`. Sin ella no existe la garantía persistente de que no se solapen dos períodos del mismo par;
- un snapshot de Locale ya incorporado que contenga, `active`, los locales obligatorios de Currency v1 (`required-locales.v1.json` del paquete de `currencies`: `en` y `es`, por `locale_id`; es una regla de completitud propia de este catálogo, no una política de Locale);
- un snapshot de Countries incorporado, igual o posterior a la versión que el snapshot declara en `country_snapshot_version`, y que contenga todos los `country_id` que referencia.

Orden de despliegue: roles → `alembic upgrade head` (0004) → API → snapshot de Countries requerido → primer snapshot de Currency → `check-integrity`.

Se incorpora con el rol `reference_loader`:

```text
REFERENCE_DATABASE_URL=postgresql://reference_loader:...@host/base \
    python -m gi_common_reference.currencies.interfaces.cli incorporate ruta/al/currencies.json
```

Antes de aprobar un snapshot se revisa qué cambiaría. Solo lee: no escribe ni toma el lock exclusivo:

```text
REFERENCE_DATABASE_URL=postgresql://reference_loader:...@host/base \
    python -m gi_common_reference.currencies.interfaces.cli diff ruta/al/currencies.json
```

Lista altas, cambios de atributos, de `status`, de reemplazos, de nombres y de asociaciones; **los cambios de estado y de vigencia salen por separado** porque son informaciones distintas. Si el snapshot sería rechazado, lista las violaciones.

Los códigos de salida son los de la sección 4 (0 `INCORPORADO`, `NO-OP`, diff calculado o catálogo íntegro; 1 `RECHAZADO` o integridad violada; 2 error operativo). La incorporación es atómica y toma su propio lock exclusivo más locks compartidos sobre los de Locale y Countries. Reglas que conviene conocer:

- El snapshot es el catálogo completo: omitir una moneda, un nombre o una asociación publicados se rechaza; un retiro es `status = inactive`, nunca la ausencia.
- **`status` y vigencia son independientes.** `status` (`active` | `inactive`) es el ciclo de vida del registro; la vigencia `[valid_from, valid_to)` es el período real de la relación país–moneda (incluye el día de inicio, excluye el de fin; `null` es no acotado). Que una relación termine se expresa fijando `valid_to`, no cambiando `status` ni borrando: la asociación sigue `active` como historia y deja de aparecer en las consultas actuales por el solo efecto de la fecha. Nada cambia por el paso del tiempo: no hay tareas que cierren períodos.
- **La historia no se reescribe.** Un `valid_from` o `valid_to` ya fijado no cambia ni se vacía; uno ausente se puede completar una única vez (p. ej. cerrar una vigencia abierta). Corregir un período publicado es dejar el registro erróneo `inactive` y publicar una asociación nueva (otro `country_currency_id`).
- Dos asociaciones `active` del **mismo** par (país, moneda) no pueden solaparse; monedas distintas en un mismo país sí (PAB y USD en PA) y una moneda puede estar en varios países. Un par puede tener varios períodos no solapados (readopción).
- Una asociación `active` **abierta** (sin `valid_to`) exige Country y Currency `active`. Al retirar una moneda hay que cerrar en el mismo snapshot la vigencia de sus asociaciones.
- El reemplazo es **0..N** (`replacement_currency_ids`): una moneda `inactive` declara todas sus sucesoras (CSK → CZK y SKK) o ninguna. El orden no importa: se guarda y se devuelve ascendente por `currency_id`. Una moneda `active` no tiene reemplazos; reactivar una moneda los limpia en el mismo snapshot. Un repetido, un `null`, el propio id, un sucesor inexistente o un ciclo se rechazan (también en la base).
- Los códigos publicados no cambian: un código alfabético nuevo es una moneda nueva (VEF → VES). El alfabético es único en todo el catálogo, incluidas las `inactive`; el numérico, solo entre las `active`.
- `minor_units` `null` significa «no aplicable» (distinto de `0`).
- Una constraint de la base violada al final de la transacción es un rechazo (salida 1) con el requisito afectado, no un error operativo.

### Deriva entre catálogos y `check-integrity`

Countries (003) no conoce Currency y puede retirar un país que todavía tiene asociaciones `active` abiertas. Eso no se puede impedir desde Currency sin crear una dependencia de Countries hacia Currency (prohibida), así que se detecta:

```text
REFERENCE_DATABASE_URL=postgresql://reference_reader:...@host/base \
    python -m gi_common_reference.currencies.interfaces.cli check-integrity
```

Sale 0 (`INTEGRO`) o 1 (`INTEGRIDAD VIOLADA`, con cada asociación y el motivo). La siguiente incorporación de Currency exige corregirlo (cerrar esas vigencias). Conviene ejecutarlo después de cada incorporación de Countries.

## 10. Consultar la trazabilidad de monedas

Cada snapshot incorporado conserva su artefacto, la versión de Locale contra la que se validaron los nombres, la de Countries que declaró y la vigente al incorporarlo, y la versión de la política de locales obligatorios:

```sql
-- runbook:currencies_snapshots
SELECT snapshot_version, content_digest, locale_snapshot_version, country_snapshot_version,
    country_current_snapshot_version, required_locales_version, provenance, incorporated_at
FROM reference.currency_snapshot ORDER BY snapshot_version;
```

Versiones por moneda: el snapshot que la introdujo y el último que cambió su contenido:

```sql
-- runbook:currencies_versions
SELECT currency_id, alphabetic_code, status, first_snapshot_version, last_changed_snapshot_version
FROM reference.currency ORDER BY alphabetic_code, currency_id;
```

Historial completo de monedas de un país (cambiar el código de país), con su `status` y su vigencia:

```sql
-- runbook:currencies_history
SELECT c.alphabetic_code, a.status, a.valid_from, a.valid_to, a.first_snapshot_version
FROM reference.country_currency a JOIN reference.currency c USING (currency_id)
WHERE a.country_id = (SELECT country_id FROM reference.country WHERE alpha2 = 'HR')
ORDER BY a.valid_from NULLS FIRST, c.alphabetic_code, a.country_currency_id;
```

Asociaciones abiertas sobre un Country o una Currency `inactive` (vacía en un catálogo íntegro):

```sql
-- runbook:currencies_integrity
SELECT country_currency_id, country_id, currency_id, country_not_active, currency_not_active
FROM reference.country_currency_integrity_violation ORDER BY country_currency_id;
```

Estas tablas, como el resto del schema `reference`, no son un contrato para los consumidores: los módulos consumidores usan la API y persisten `currency_id`.

## 11. Incorporar un snapshot de unidades de medida

El snapshot lo produce PREP según `contracts/units-snapshot.v1.schema.json` (ejemplo sintético y **no productivo** en `contracts/units-snapshot.v1.example.json`). Requisitos: la migración 0005 aplicada y un snapshot de Locale incorporado con `en` y `es` `active` (política `required-locales.v1.json` del paquete de `units`, propia de este catálogo). Units no depende de Regions, Countries ni Currency.

Orden de despliegue: roles → `alembic upgrade head` (0005) → API → primer snapshot de Units.

```text
REFERENCE_DATABASE_URL=postgresql://reference_loader:...@host/base \
    python -m gi_common_reference.units.interfaces.cli diff ruta/al/units.json
REFERENCE_DATABASE_URL=postgresql://reference_loader:...@host/base \
    python -m gi_common_reference.units.interfaces.cli incorporate ruta/al/units.json
```

`diff` solo lee (sin lock exclusivo ni escrituras) y lista altas, cambios de `status`, de símbolo, códigos completados, factores y desplazamientos (anterior → nuevo) y nombres, o las violaciones si el snapshot sería rechazado. Códigos de salida como en la sección 4. Reglas que conviene conocer:

- El snapshot es el catálogo completo: omitir una magnitud, unidad, asociación o nombre publicados se rechaza; un retiro es `status = inactive`.
- Factores y desplazamientos viajan como texto en forma canónica (`0.45359237`, `5/9`, `273.15`); un factor que no es decimal finito se escribe como fracción irreducible. La transformación es `ref = (valor + offset) × factor`; en una magnitud `linear` el desplazamiento es `0` (por eso °C como diferencia de temperatura no lleva 273.15).
- Cada código UCUM se valida contra la tabla oficial empaquetada (`units/infrastructure/ucum/ucum-essence.xml`, UCUM 2.2, sin modificar; ver su `NOTICE.md`) y su escala, dimensión y desplazamiento deben coincidir con el factor declarado respecto de la unidad de referencia. Actualizar esa tabla es un cambio revisado del repositorio.
- Los códigos UCUM, UNECE y de magnitud quedan ligados a una sola identidad, incluidas las inactivas, y no cambian una vez publicados (un código ausente se puede completar una vez). La unidad de referencia y el tipo de conversión de una magnitud no cambian.
- Una magnitud `active` exige su asociación de referencia (factor `1`, desplazamiento `0`) y su unidad de referencia `active`.
- Cada snapshot se conserva íntegro en `unit_snapshot.artifact`: las conversiones con `catalog_version` usan esas definiciones, así que incorporar una versión nueva nunca altera un resultado histórico.

## 12. Consultar la trazabilidad de unidades de medida

Cada snapshot incorporado conserva su digest, la versión de Locale contra la que se validó, la de la política de locales, la de la tabla UCUM y su procedencia:

```sql
-- runbook:units_snapshots
SELECT snapshot_version, content_digest, locale_snapshot_version, required_locales_version,
    ucum_table_version, provenance, incorporated_at
FROM reference.unit_snapshot ORDER BY snapshot_version;
```

Versiones por unidad y por asociación (el snapshot que la introdujo y el último que la cambió):

```sql
-- runbook:units_versions
SELECT u.unit_id, u.symbol, u.ucum_code, u.status, k.code AS quantity_kind, a.factor, a."offset",
    a.status AS association_status, a.first_snapshot_version, a.last_changed_snapshot_version
FROM reference.quantity_kind_unit a
JOIN reference.unit u ON u.unit_id = a.unit_id
JOIN reference.quantity_kind k ON k.quantity_kind_id = a.quantity_kind_id
ORDER BY k.code, u.symbol COLLATE "C", u.unit_id;
```

## 12b. Incorporar un snapshot de Administrative Subdivisions

El snapshot lo produce PREP según `contracts/subdivision-snapshot.v1.schema.json` (ejemplo sintético y **no productivo** en `contracts/subdivision-snapshot.v1.example.json`). Requisitos: la migración 0006 aplicada, un snapshot de Locale incorporado con `en` y `es` activos (política propia `required-locales.v1.json`) y un snapshot de Countries incorporado cuya versión se declara en `country_snapshot_version`. Subdivisions depende directamente de Locale y Countries; Regions/Subregions es dependencia transitiva a través de Countries.

Orden de despliegue: roles → `alembic upgrade head` (0006 o posterior) → API → snapshot de Subdivisions.

```text
REFERENCE_DATABASE_URL=postgresql://reference_loader:...@host/base \
    python -m gi_common_reference.subdivisions.interfaces.cli diff ruta/al/subdivisions.json
REFERENCE_DATABASE_URL=postgresql://reference_loader:...@host/base \
    python -m gi_common_reference.subdivisions.interfaces.cli incorporate ruta/al/subdivisions.json
```

`diff` solo lee y muestra altas/cambios de subdivisiones, recodificaciones, nombres, alias y cobertura, o las violaciones. Reglas operativas relevantes:

- El snapshot es el catálogo completo y declara cobertura para cada país de Countries vigente (`pending`, `complete` o `not_applicable`, con justificación). Omitir filas publicadas se rechaza; un retiro es `status = inactive` con `valid_to` y sucesores opcionales 0..N.
- El perfil de selección empaquetado (`subdivisions/infrastructure/selection-profile.v1.json`) incluye categorías principales (provincia, estado, cantón, región administrativa nacional, territorio, distrito federal y equivalentes) y excluye departamentos, municipios, localidades y niveles inferiores. Un país sin subdivisiones elegibles se declara `not_applicable` con justificación; no se afirma cobertura mundial completa.
- `iso_code` debe tener formato ISO 3166-2 completo (`AR-B`) y su prefijo coincidir con el `alpha2` del país. Un cambio de código requiere recodificación declarada con provenance; reutilizar un código ajeno exige reasignación declarada. La unicidad de códigos activos y el solapamiento temporal de vigencias se protegen en la base.
- La identidad `subdivision_id` es estable ante renombres; los consumidores almacenan `subdivision_id`. La API `GET /v1/subdivisions*` es de solo lectura y los retirados se excluyen por defecto de listados y sugerencias.

## 12c. Incorporar un snapshot de zonas horarias (Time Zones)

El snapshot lo produce PREP según `contracts/time-zones-snapshot.v1.schema.json` y el perfil
`tzdb-iana-v1` de [`specs/010-time-zones/entrega-prep.md`](../specs/010-time-zones/entrega-prep.md).
En la etapa Reference el ejemplo `contracts/time-zones-snapshot.v1.example.json` es sintético y no
productivo; requiere Locale y Countries ya incorporados. `incorporate` y `diff` rechazan un
`tzdb.profile` distinto de `tzdb-iana-v1` y una asociación país-zona nueva con un país `inactive` (las
vigentes se conservan aunque el país haya pasado a `inactive`). `diff` muestra además lo que
cambiaría en `/v1/time-zones/version`: tzdb, procedencia y versiones de Locale y Countries (las
vigentes al incorporar).

```text
REFERENCE_DATABASE_URL=postgresql://reference_loader:...@host/base \
  python -m gi_common_reference.timezones.interfaces.cli incorporate ruta/al/time-zones.json
REFERENCE_DATABASE_URL=postgresql://reference_loader:...@host/base \
  python -m gi_common_reference.timezones.interfaces.cli diff ruta/al/time-zones.json
```

**Qué edición usa el motor.** `zoneinfo` lee primero los datos del sistema (`TZPATH`) y solo si no
están usa el paquete `tzdata` (mínimo 2026.6 = IANA 2026f). Desplegar con
`pip install -c constraints.txt ...`. Actualizar el paquete **no alcanza** en un sistema que trae su
propia base. En cada despliegue, comprobar `data.runtime.tzdb_version` en `/v1/time-zones/version`.
Si es anterior a 2026f, o es `null` (sin edición declarada o fuentes mezcladas), comprobar además con
el mismo intérprete y entorno del servicio:

```text
python -c "from datetime import datetime as d; from zoneinfo import ZoneInfo as Z; print(d(2026,11,15,12,tzinfo=Z('America/Havana')).utcoffset())"
```

Debe imprimir `-1 day, 20:00:00` (UTC-4). Si imprime `-1 day, 19:00:00`, actualizar la base del
sistema o arrancar el servicio con `PYTHONTZPATH` vacío para que use el paquete, y reiniciar el
proceso. PostgreSQL usa su propia base o la del sistema según cómo se compiló (`AT TIME ZONE`): se
comprueba aparte.

Códigos: `0` incorporado/no-op/diff; `1` snapshot inválido o rechazado (violaciones `RF-n`); `2`
error operativo. La versión del catálogo (`snapshot_version`) es distinta de `tzdb_version` y de la
versión tzdb del runtime; `/v1/time-zones/version` informa `runtime.compatible` y
`runtime.unavailable_zones`. `runtime.tzdb_version` es la edición de la fuente que usa
`zoneinfo` para las zonas `active` (datos del sistema en `TZPATH` o, si no están, el paquete
`tzdata`); es `null` si la fuente no declara su edición o si hay varias ediciones.

## 13. Incorporar un release completo

PREP publica cada release (p. ej. v1.0.0: Locales v2, Regions v1, Countries v1, Currencies v1 y Units v1) en una carpeta `catalogs/` con un `index.json` que declara, por catálogo y versión, la ruta del snapshot, su `sha256` y su `content_digest`. Para incorporar el release entero en un solo paso (spec 007), desde la raíz del repositorio y con el rol `reference_loader`:

**Qué catálogos debe declarar.** Obligatorios: `locales`, `regions`, `countries`, `subdivisions`, `currencies` y `units`. `timezones` es **opcional** hasta que PREP lo publique (spec 010, RF-24): si el índice no lo declara, el comando avisa `aviso: el release no declara timezones (catálogo opcional): se omite…`, lo muestra `OMITIDO` en el resumen y no toca ese catálogo; si lo declara, se valida e incorpora como los demás (requiere la migración 0007). Un catálogo que no esté en el grafo se rechaza. El release v1.0.0 es anterior a Administrative Subdivisions y no declara `subdivisions`: este comando lo rechaza (salida 2); sus cinco catálogos se cargan con las CLIs individuales (secciones 4, 5, 7, 9 y 11).

PowerShell:

```powershell
$env:REFERENCE_DATABASE_URL = 'postgresql://reference_loader:...@host:5432/base'
python -m gi_common_reference.release.cli diff ruta\al\release\catalogs
python -m gi_common_reference.release.cli incorporate ruta\al\release\catalogs
Remove-Item Env:REFERENCE_DATABASE_URL
```

bash:

```bash
export REFERENCE_DATABASE_URL='postgresql://reference_loader:...@host:5432/base'
python -m gi_common_reference.release.cli diff ruta/al/release/catalogs
python -m gi_common_reference.release.cli incorporate ruta/al/release/catalogs
unset REFERENCE_DATABASE_URL
```

Qué hace `incorporate`:

1. Verifica el `sha256` de **cada** snapshot contra `index.json` (y que el índice declare los catálogos del grafo y ningún otro, salvo los opcionales que puede omitir, con rutas `catalogs/…` dentro de la carpeta). Si algo no coincide sale con 2, lista cada problema y **no toca la base**: volver a copiar el release.
2. Toma el orden de [`dependency-graph.json`](dependency-graph.json) (hoy `locales → regions → countries → subdivisions → currencies → units → timezones`; dentro de un catálogo, versiones ascendentes) y ejecuta para cada snapshot **la misma CLI** de las secciones 4, 5, 7, 12b, 9, 11 y 12c (`python -m gi_common_reference.<catálogo>.interfaces.cli incorporate <archivo>`), mostrando su salida con el prefijo `[<catálogo> v<n>]`. Las reglas, validaciones y mensajes son los de esa CLI.
3. Se detiene en el primer `RECHAZADO` (con el catálogo y sus violaciones) o error operativo; lo siguiente queda `NO EJECUTADO`.
4. Si no se detuvo, ejecuta `currencies check-integrity`.
5. Imprime un resumen de una línea por catálogo y la integridad, y `RESULTADO`.

| Código de salida | Significado |
|---|---|
| 0 | cada snapshot declarado `INCORPORADO` o `NO-OP`, e `INTEGRO` (un opcional omitido no cambia el código) |
| 1 | `RECHAZADO` en un catálogo (se detiene) o `INTEGRIDAD VIOLADA` |
| 2 | error operativo: variable ausente, índice o grafo inválidos, `sha256` distinto, falla de una CLI o de la base |

**No hay una transacción conjunta.** Cada catálogo es atómico por separado (lo garantiza su CLI); si el release se detiene en Countries, Locales y Regions quedan incorporados. El comando es idempotente: corregida la causa, volver a ejecutarlo da `NO-OP` en lo ya incorporado y continúa con lo pendiente. Lo mismo tras un corte de conexión.

**`diff` no escribe.** Ejecuta `diff` en Countries, Subdivisions, Currencies, Units y Time Zones (si el release lo declara) y declara `SIN DIFF` en Locales y Regions, que no tienen `diff` (se validan al incorporar). No se detiene en un rechazo. Como `diff` compara contra la base **actual**, el resultado de un catálogo que depende de otro que este release todavía no incorporó se marca `(provisional)`: en una base vacía, Countries aparece `RECHAZADO (provisional)` porque Locale aún no tiene snapshot, y eso no cambia el código de salida (solo un rechazo no provisional, un error o la integridad violada lo hacen). La verificación definitiva es `incorporate`.

**Banderas.** Siguen siendo package-data de Countries (ver «Banderas» en la sección 7): este comando **no** las copia. Copiar los SVG de la carpeta `assets` del índice (`catalogs/countries/country-snapshot.v1.flags`) a `src/gi_common_reference/countries/assets/flags/` y reinstalar el paquete es tarea del mantenedor, antes de incorporar. Si faltan, Countries se rechaza con `RF-49 … el asset no existe en el repositorio` y el comando agrega una nota que lo explica.

El comando no recalcula el `content_digest` (lo verifica la CLI de cada catálogo) ni imprime la URL de conexión: hereda la política de las CLIs y, por defensa, reemplaza la URL o su contraseña si aparecieran en la salida. Para cambiar un solo catálogo se siguen usando las CLIs individuales. El grafo se lee de `docs/dependency-graph.json` de esta copia del repositorio; `--graph <ruta>` permite otro. El grafo no se empaqueta en el wheel: con una instalación no editable (`pip install .`) el comando no lo encuentra, sale con 2 y hay que pasar `--graph <copia del repositorio>/docs/dependency-graph.json`.
