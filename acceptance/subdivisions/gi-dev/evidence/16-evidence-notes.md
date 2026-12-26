# Notas de evidencia — REFE-11 en `gi-dev`

Este archivo documenta la procedencia, las instrucciones de reproducción y la semántica de los
campos de la evidencia. No contiene contraseñas ni cadenas de conexión; las credenciales se
resuelven desde el almacén privado fuera del repositorio (`~/.gi/gi-dev/`).

## Procedencia y reproducción

- **Base:** `gi-dev` (`gletzbwuvmwjkmoufmyj`), PostgreSQL 17.12, TLS `verify-full` con la CA
  privada del proyecto. Las credenciales se usan solo en memoria/entorno de proceso y no se
  escriben en evidencia.
- **Migración ejecutada (sesión del 2026-12-26):**
  1. `python -m alembic current` → `0005`.
  2. `REFERENCE_MIGRATION_DATABASE_URL=<postgres vía pooler>` +
     `REFERENCE_MIGRATION_ROLE=reference_owner`:
     `python -m alembic upgrade 0006` → exit 0.
  3. `python -m alembic current` → `0006`.
  - `0007` (Time Zones) no se aplicó. El detalle de objetos y dueños está en
    `15-provenance-and-environment.json`.
- **Snapshot:** bytes exactos de `catalogs/subdivisions/subdivision-snapshot.v1.json` del
  commit `cc731586c74add7f74746126b1def9c3fb22dc6d` de PREP (PR #11). SHA-256 de archivo y
  `content_digest` verificados en `15-provenance-and-environment.json`.
- **CLI real de REFERENCE (desde el checkout de `develop` actualizado):**
  - `REFERENCE_DATABASE_URL=<rol reference_loader vía pooler>`:
    `python -m gi_common_reference.subdivisions.interfaces.cli diff <snapshot>` → `DIFF
    snapshot_version=1: 8550 cambio(s)` (`01-diff.txt`).
  - La misma CLI con `incorporate <snapshot>` → `INCORPORADO snapshot_version=1`
    (`02-incorporate.txt`).
  - Repetición de `incorporate` → `NO-OP snapshot_version=1 ya incorporado` (`04-noop.txt`);
    huellas de las 6 tablas antes/después en `03-post-incorporate.json`.
- **Verificación de API:** dos ejecuciones locales de `uvicorn --factory
  gi_common_reference.app:app_from_environment` contra `gi-dev`, una con
  `REFERENCE_READER_DATABASE_URL` del rol `reference_loader` (`05`/`06`) y otra del rol
  `reference_reader` (`11`/`14`). La salida de cada servidor se guardó sin secretos.
- **Verificación de solo lectura:** conexión directa como `reference_reader` e intentos en
  transacciones revertidas sobre `INSERT`, `UPDATE`, `DELETE`, `CREATE TABLE`, `UPDATE` de
  snapshot y `DELETE` de cobertura (`12-reader-write-denied.json`).

## Semántica de campos

- **`01-diff.txt` / `02-incorporate.txt` / `04-noop.txt`:** salida textual íntegra de la CLI;
  `01` contiene la cabecera y las 8550 líneas de cambios.
- **`03-post-incorporate.json`:**
  - `identity`: `[current_user, current_database, version(), inet_server_addr, inet_server_port]`.
  - `snapshot_meta`: `[snapshot_version, content_digest, locale_snapshot_version,
    country_snapshot_version, required_locales_version, selection_profile_version,
    incorporated_at]`.
  - `coverage_examples[].justification`: truncada a 160 caracteres en este archivo histórico;
    el texto completo de los 249 países está en `17-coverage-justifications.json`.
  - `subdivision_summary`: `[status, count, distinct_countries, min_valid_from, max_valid_from,
    with_valid_to, with_successors]`.
  - `noop.before` / `noop.after`: mapa `tabla -> [count, md5(string_agg(t::text))]`.
- **`03-post-incorporate.json` (campos de permisos):**
  - `reader_privileges`: `[SELECT, INSERT, UPDATE, DELETE sobre reference.subdivision, USAGE sobre schema reference]` para `reference_reader`.
  - `role_attrs`: por fila `[rolname, rolsuper, rolcreaterole, rolcreatedb, rolreplication, rolbypassrls, rolcanlogin]` (7 elementos; el último `true` es `rolcanlogin`).
  - `loader_checks`: `[USAGE schema, CREATE schema, DELETE subdivision, TRUNCATE subdivision, UPDATE subdivision_snapshot, DELETE subdivision_coverage]` para `reference_loader` (falso = denegado donde corresponde).
- **`05-api-queries.json` y `11-reader-api-queries.json`:** por cada consulta, `status`,
  `pass` y `observed` con los valores comprobados (conteos, coberturas, códigos, locale
  efectivo, `name_is_fallback`, error o estado 405).
- **`07-integrity-permissions.json`:**
  - `triggers_enabled`: `[habilitados, total]`.
  - `reader_all_tables`: mapa tabla → `{select, insert, update, delete}`.
  - `loader_forbidden`: `[DELETE, TRUNCATE, CREATE schema]`.
  - `name_locale_counts`: pares `[locale_code, count]`.
- **`09-reader-config.json` y `12-reader-write-denied.json`:**
  - `role` en `09`: orden `rolname, rolsuper, rolinherit, rolcreaterole, rolcreatedb,
    rolcanlogin, rolreplication, rolbypassrls, rolconnlimit` (9 campos).
  - `role` en `12`: los mismos 8 campos sin `rolconnlimit`.
  - `schema_privileges`: `[USAGE, CREATE]`.
  - `tables[].privs` / `subdivision_table_privileges`: `[SELECT, INSERT, UPDATE, DELETE,
    TRUNCATE]`.
  - `loader_checks`: `[USAGE schema, CREATE schema, DELETE subdivision, TRUNCATE subdivision,
    UPDATE snapshot, DELETE coverage]`.
  - `write_attempts`: intentos revertidos; `blocked` verdadero y `sqlstate` `42501` significa
    privilegio insuficiente.
- **`13-reader-rotation-audit.json`:** fases con marcas UTC reales (archivo de credencial y
  captura), alcance del cambio y verificación posterior; sin valores secretos.
- **`15-provenance-and-environment.json`:** objetos con etiquetas para rol, privilegios,
  dependencias (versiones, digests y conteos), fuente del snapshot, estado de migración y
  dueños de relaciones/rutinas de `reference`; `migration.command_sequence` resume la
  secuencia ejecutada y `alembic_current_now`/DB confirman `0006`.
- **`15-alembic-current.txt`:** salida de `python -m alembic current` (lectura) confirmando `0006`.
- **`17-coverage-justifications.json`:** 249 filas completas `{alpha2, country_id, status,
  justification}` ordenadas por `alpha2`.
