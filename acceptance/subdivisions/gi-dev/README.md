# Cierre REFE-11 en Supabase `gi-dev`

Evidencia de la incorporación del snapshot mundial aprobado de Administrative Subdivisions PREP v1
en `gi-dev` y de la verificación posterior. **No contiene credenciales ni URLs de conexión**; los
secretos permanecen fuera del repositorio.

## Identidad y estado verificado

- Proyecto: `gi-dev`, ref `gletzbwuvmwjkmoufmyj`, Session pooler
  `aws-0-sa-east-1.pooler.supabase.com:5432`, base `postgres`, PostgreSQL `17.12`.
- TLS `verify-full`; huella SHA-256 (DER) de la CA comprobada:
  `80:70:25:AD:50:D4:ED:21:9D:2C:9C:7D:29:9C:00:4F:82:4E:B0:0C:F7:F6:5A:FE:F6:07:D0:7B:72:E6:CA:FA`.
- Migración al iniciar: `0005`. Se aplicó la migración prevista **`0006`** con
  `REFERENCE_MIGRATION_ROLE=reference_owner`; estado final `0006`. No se aplicó `0007`
  (Time Zones).
- Dependencias presentes: Locales v2 (`sha256:39fe0b00…`), Regions v1 (`sha256:752b8bb7…`),
  Countries v1 (`sha256:552e04c2…`), 249 países, 8159 locales, integridad de Currency sin
  violaciones.
- Snapshot PREP v1 (commit fuente `cc731586c74add7f74746126b1def9c3fb22dc6d`):
  - SHA-256 archivo: `sha256:904ee3e365128238f12269d7bb607198d14a75aab28096e342a8d16ca46985ec`.
  - `content_digest`: `sha256:c0d42fa6058630d8474527bc2bbdb29f3986a93f0c384c19a20194996ff74386`.

## Incorporación y verificación

- `diff` CLI real: `DIFF snapshot_version=1: 8550 cambio(s)` = 2767 subdivisiones + 5534 nombres +
  249 coberturas (exit 0; salida completa en `01-diff.txt`).
- `incorporate` CLI real: `INCORPORADO snapshot_version=1` (2767 nuevas, 0 actualizaciones,
  0 recodificaciones, 249 coberturas).
- Estado persistido: 1 snapshot, 2767 subdivisiones activas, 5534 nombres (`en` 2767 / `es` 2767),
  0 alias, 249 coberturas (156 `complete`, 93 `not_applicable`), 0 recodificaciones; digest del
  `artifact` recalculado coincide con el aprobado.
- Integridad: 48 constraints, 20/20 triggers habilitados, 0 huérfanos/faltantes/inconsistencias
  de cobertura, 0 violaciones de Currency, 85 relaciones y 40 rutinas de `reference` con dueño
  `reference_owner` (0 objetos con otro dueño). La procedencia, la secuencia de migración y las
  dependencias (versiones, digests y conteos) están en `15-provenance-and-environment.json`.
- Permisos: `reference_loader` con `SELECT`/`INSERT` en las 6 tablas, `UPDATE` solo de columnas
  permitidas, sin `DELETE`/`TRUNCATE`/`CREATE`; `reference_reader` solo `SELECT` (sin escritura ni
  `CREATE` sobre el schema); `PUBLIC`/`anon`/`authenticated` sin privilegios de tabla.
- Segunda incorporación: `NO-OP snapshot_version=1 ya incorporado`; huellas de las 6 tablas
  idénticas antes/después.
- API real sobre `gi-dev`: 10/10 consultas representativas PASS en ambas conexiones (`05` y
  `11`), con los valores observados por consulta guardados en esos archivos: listado 2767,
  AR `complete` con 24 códigos, PR `not_applicable`, búsqueda `cordoba` con homónimos AR-X y
  ES-CO, detalle `es`, fallback `fr → en`, `resolve ar-b`, cobertura histórica, 404 y 405. La
  corrida inicial usó `reference_loader`; la final se conectó como `reference_reader`.

## Prueba con `reference_reader` (completada)

`reference_reader` está configurado como rol `LOGIN` sin privilegios elevados ni membresías,
`USAGE` en `reference`, `SELECT` en las 33 tablas/vistas de catálogo y ningún permiso de
escritura (`alembic_version` sin acceso). Antes de cambiar su credencial se verificó que no
hubiera conexiones activas de `reference_reader` ni consumidores conocidos usando esa contraseña
para `gi-dev` (el servicio local de `gi-design-system` usa su propio contenedor y su propia
contraseña).

Con autorización explícita del responsable se generó una contraseña única y robusta, se guardó
fuera del repositorio en `~/.gi/gi-dev/reference-reader.json` (ACL solo de la cuenta local, sin
secreto en evidencia) y se ejecutó `ALTER ROLE reference_reader PASSWORD` en `gi-dev`. No se
modificaron atributos, permisos ni otros roles, y la migración permaneció en `0006`.

- **API real conectada como `reference_reader`:** 10/10 consultas representativas PASS y
  `POST /v1/subdivisions` → 405 (`11-reader-api-queries.json`).
- **Solo lectura:** los intentos directos como `reference_reader` de `INSERT`, `UPDATE`,
  `DELETE`, `CREATE TABLE`, `UPDATE subdivision_snapshot` y `DELETE subdivision_coverage` fueron
  rechazados con `InsufficientPrivilege` / SQLSTATE `42501`; huellas de las 6 tablas idénticas
  antes/después (`12-reader-write-denied.json`).
- **Auditoría de la rotación:** condiciones previas, alcance, almacenamiento y resultado en
  `13-reader-rotation-audit.json`; salida del servidor de prueba en `14-uvicorn-reader.log`.

## Evidencia

- `evidence/01-diff.txt`: salida completa del `diff` real.
- `evidence/02-incorporate.txt`: salida de la incorporación.
- `evidence/03-post-incorporate.json`: conteos, cobertura, integridad y permisos consultados.
- `evidence/04-noop.txt`: salida de la segunda incorporación.
- `evidence/05-api-queries.json`: 10 consultas API reales (rol `reference_loader`) con valores
  observados por consulta.
- `evidence/06-uvicorn.log`: log del servidor de prueba inicial (sin secretos).
- `evidence/07-integrity-permissions.json`: integridad del artefacto, constraints, triggers y
  privilegios.
- `evidence/08-manifest-sha256.txt`: SHA-256 de los 17 archivos `01`–`07` y `09`–`17` (incluye
  los dos `15-*`; el manifiesto no se incluye a sí mismo).
- `evidence/09-reader-config.json`: configuración y privilegios verificados de `reference_reader`.
- `evidence/10-reader-api-status.json`: estado final de la verificación (completada).
- `evidence/11-reader-api-queries.json`: 10 consultas API reales conectadas como `reference_reader`,
  con los valores observados por consulta.
- `evidence/12-reader-write-denied.json`: intentos de escritura rechazados y estado invariante.
- `evidence/13-reader-rotation-audit.json`: auditoría previa, fases con marcas UTC reales y
  alcance de la rotación autorizada.
- `evidence/14-uvicorn-reader.log`: log del servidor de prueba con `reference_reader`.
- `evidence/15-alembic-current.txt`: salida de `alembic current` confirmando `0006`.
- `evidence/15-provenance-and-environment.json`: proceso de migración, roles, dueños, dependencias
  y fuente exacta del snapshot.
- `evidence/16-evidence-notes.md`: instrucciones de reproducción y semántica de campos.
- `evidence/17-coverage-justifications.json`: justificaciones completas de los 249 países.

Los archivos de `evidence/` se preservan con bytes exactos (`-text` en `.gitattributes`).

## Límites

- No se aplicó la migración `0007` de Time Zones.
- No se tocaron otros proyectos, entornos, tags ni releases.
- No se modificaron `reference_loader`, otros usuarios ni otros entornos; la contraseña nueva
  quedó solo en el almacén privado fuera del repositorio y nunca en la evidencia.
- No se exportó ni se cambió la contraseña de `reference_loader`.
