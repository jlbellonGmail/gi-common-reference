# Cargar un release de PREP en Supabase (gi-dev), paso a paso

Guía práctica para actualizar la base de **gi-dev** (Supabase) con un release de
`gi-common-reference-prep`. Complementa el runbook general ([`operacion.md`](operacion.md), §2 y §13)
con lo que cambia en Supabase.

> **Ninguna contraseña va en este repositorio ni en el chat.** Las credenciales se guardan en el
> documento privado de Drive (`supabase.md`) o en un gestor de contraseñas. Esta guía solo
> dice dónde se usan.

## Estado actual

Registro del 2026-12-07.

| Qué | Valor |
|---|---|
| Proyecto Supabase | `gi-dev`, ref `gletzbwuvmwjkmoufmyj`, región `sa-east-1` |
| Conexión | Session pooler: `aws-0-sa-east-1.pooler.supabase.com:5432`, base `postgres` |
| Migración | `0005 (head)` |
| Release cargado | PREP v1.0.0: Locales v2, Regions v1 (5 + 17), Countries v1 (249, con bandera), Currencies v1 (176 monedas, 262 asociaciones), Units v1 (50 unidades, 14 magnitudes); integridad `INTEGRO` |

## Qué hicimos y por qué (2026-12-07)

1. **Banderas al repositorio (PR #15).** Las 249 banderas SVG de PREP se copiaron sin cambios a
   `src/gi_common_reference/countries/assets/flags/`. Sin ellas, Countries rechaza el snapshot
   (`RF-49 … el asset no existe`).
2. **Diagnóstico de la base.** La base tenía los roles y el schema `reference`, pero solo la
   migración `0001` (Locales).
3. **Conexión.** Se usó el Session pooler con el usuario `postgres.<ref>`. La contraseña se pasa con
   `PGPASSWORD`, no dentro de la URL ni con `Read-Host` (ver «Problemas conocidos»).
4. **Permiso de dueño.** El schema `reference` es de `reference_owner`. El usuario `postgres` era
   miembro de ese rol pero no heredaba sus permisos (`permission denied for schema reference`). Se
   ejecutó una sola vez:
   `grant reference_owner to postgres with inherit true, set true;`
5. **Migración** `0001 → 0005` con `alembic upgrade head`.
6. **Carga del release completo** con el comando de 007: un solo paso para los cinco catálogos.
7. **Seguridad.** Se cambió la contraseña de `postgres`, porque había quedado expuesta en una
   conversación.

## Paso a paso para la próxima vez

Todo se hace en **una terminal PowerShell** (Warp), **una línea por vez**, desde la carpeta del
repositorio.

**0. Requisitos.** Tener `develop` actualizado y el `.venv` creado (ver `docs/desarrollo.md`), y el
release nuevo en `D:\proyectos\gi-common-reference-prep\catalogs`. Si el release trae banderas
nuevas o cambiadas, primero hay que copiarlas a
`src/gi_common_reference/countries/assets/flags/` en un PR, igual que el PR #15.

```powershell
cd D:\proyectos\gi-common-reference
git checkout develop; git pull
```

**1. Contraseña.** Usar la de `postgres` que está en Drive, entre comillas simples. Si contiene una
`'`, escribirla doble (`''`).

```powershell
$env:PGPASSWORD = 'CONTRASEÑA_DE_POSTGRES'
```

**2. Conexión.** La URL va sin contraseña; se usa la misma para migrar y para cargar.

```powershell
$env:REFERENCE_MIGRATION_DATABASE_URL = "postgresql://postgres.gletzbwuvmwjkmoufmyj@aws-0-sa-east-1.pooler.supabase.com:5432/postgres"
```

```powershell
$env:REFERENCE_DATABASE_URL = $env:REFERENCE_MIGRATION_DATABASE_URL
```

**3. Migraciones.** Solo hace algo si el repositorio trae migraciones nuevas. Cuando todo sale bien
no imprime nada.

```powershell
.venv\Scripts\alembic upgrade head
```

```powershell
.venv\Scripts\alembic current
```

Tiene que mostrar `(head)`.

**4. Vista previa del release.** No escribe nada en la base.

```powershell
.venv\Scripts\python -m gi_common_reference.release.cli diff D:\proyectos\gi-common-reference-prep\catalogs
```

**5. Carga.**

```powershell
.venv\Scripts\python -m gi_common_reference.release.cli incorporate D:\proyectos\gi-common-reference-prep\catalogs
```

Al final muestra `RESUMEN` y `RESULTADO`. Así se interpreta:

| `RESULTADO` | Qué significa |
|---|---|
| `OK (código 0)` | Todo quedó cargado. `NO-OP` = ya estaba cargado, no cambió nada. |
| código 1 | Un catálogo fue `RECHAZADO`: muestra cuál y por qué. Los catálogos anteriores quedan cargados; se corrige y se vuelve a ejecutar (lo ya cargado da `NO-OP`). |
| código 2 | Error de conexión, de archivos o de `sha256`. No se escribió nada. |

**6. Limpiar la terminal.**

```powershell
Remove-Item Env:PGPASSWORD, Env:REFERENCE_DATABASE_URL, Env:REFERENCE_MIGRATION_DATABASE_URL
```

## Comprobar el estado desde el navegador

En Supabase → **SQL Editor** (solo lectura):

```sql
select
  (select version_num from reference.alembic_version)                 as migracion,
  (select max(snapshot_version) from reference.locale_snapshot)       as locales,
  (select max(snapshot_version) from reference.region_snapshot)       as regions,
  (select max(snapshot_version) from reference.country_snapshot)      as countries,
  (select max(snapshot_version) from reference.currency_snapshot)     as currencies,
  (select max(snapshot_version) from reference.unit_snapshot)         as units,
  (select count(*) from reference.country)                            as paises;
```

## Problemas conocidos (Supabase y Warp)

| Síntoma | Causa | Solución |
|---|---|---|
| `fe_sendauth: no password supplied` | En Warp, `Read-Host` no recibe lo pegado y la contraseña queda vacía. | Usar `$env:PGPASSWORD = '...'` (paso 1). |
| Aparecen `>` y la terminal no responde | Se pegaron varias líneas juntas y quedó una comilla o un paréntesis abierto. | `Ctrl+C` o pestaña nueva (`Ctrl+T`); pegar de a una línea. |
| `permission denied for schema reference` | `postgres` no hereda los permisos de `reference_owner`. | Una vez, como `postgres`: `grant reference_owner to postgres with inherit true, set true;` (ya aplicado en gi-dev). |
| `PGOPTIONS="-c role=…"` no cambia el rol | El pooler de Supabase descarta esa opción. | No usarlo; usar el `grant` de arriba. |
| SQL Editor: `Unable to reach the server` | Falla momentánea del panel. | Reintentar, o ejecutar el SQL desde la terminal. |
| La sugerencia de Warp «Use the provided password…» | Es el asistente de IA de Warp. | No aceptarla: le enviaría la contraseña. |
| Panel «Last migration: No migrations» | Ese dato es de las migraciones propias de Supabase, no de las de este repositorio. | Ignorarlo; usar `alembic current`. |

## Pendientes (no urgentes)

- **Rol de carga.** La carga se hizo con `postgres`. El runbook prevé el rol `reference_loader`, que
  tiene menos permisos. Para usarlo se necesita su contraseña y el usuario
  `reference_loader.gletzbwuvmwjkmoufmyj` en `REFERENCE_DATABASE_URL`.
- **Dueño de las tablas.** Las tablas de las migraciones `0002`–`0005` quedaron con dueño
  `postgres`; las de `0001` tienen dueño `reference_owner`. Funciona igual, pero no es uniforme. Se
  puede unificar con `ALTER TABLE … OWNER TO reference_owner`.
- **Actualizar Postgres en Supabase.** El panel ofrece una versión más nueva. Conviene hacerlo con
  tiempo y con un backup previo, y después repetir la consulta de comprobación.

## Antes: crear la versión nueva en PREP

Este documento empieza cuando el release ya existe. Cómo se produce una versión nueva de un
catálogo (fuente oficial, `build`, verificación, PR y release con tag `vX.Y.Z`) está en PREP:
[`docs/nueva-version-de-catalogos.md`](https://github.com/jlbellonGmail/gi-common-reference-prep/blob/develop/docs/nueva-version-de-catalogos.md).

Al cargar, usar siempre el `catalogs/` del **tag** de PREP, no el de `develop`:

```powershell
git -C D:\proyectos\gi-common-reference-prep checkout vX.Y.Z
```

Al terminar, volver PREP a `develop`:

```powershell
git -C D:\proyectos\gi-common-reference-prep checkout develop
```
