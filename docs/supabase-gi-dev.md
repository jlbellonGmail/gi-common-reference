# Cargar un release de PREP en Supabase (gi-dev), paso a paso

Guía práctica para actualizar la base de **gi-dev** (Supabase) con un release de
`gi-common-reference-prep`. Complementa el runbook general ([`operacion.md`](operacion.md), §2 y §13)
con lo que cambia en Supabase.

> **Ninguna contraseña va en este repositorio ni en el chat.** Las credenciales se guardan en el
> documento privado de Drive (`supabase.md`) o en un gestor de contraseñas. Esta guía solo
> dice dónde se usan.

## Estado actual

Registro inicial del 2026-12-07; conexión restringida verificada el 2026-12-08.

| Qué | Valor |
|---|---|
| Proyecto Supabase | `gi-dev`, ref `gletzbwuvmwjkmoufmyj`, región `sa-east-1` |
| Conexión | Session pooler: `aws-0-sa-east-1.pooler.supabase.com:5432`, base `postgres` |
| Migración | `0006` aplicada (0007 de Time Zones no aplicada) |
| Catálogos cargados | PREP v1.0.0: Locales v2, Regions v1 (5 + 17), Countries v1 (249, con bandera), Currencies v1 (176 monedas, 262 asociaciones), Units v1 (50 unidades, 14 magnitudes); más Administrative Subdivisions v1 (2767 subdivisiones, 5534 nombres, 249 coberturas) incorporado aparte desde el índice de PREP (PR #11); integridad `INTEGRO` |
| Cierre REFE-11 | Evidencia en `acceptance/subdivisions/gi-dev/`; contraseña de `reference_reader` configurada con autorización y guardada fuera del repositorio; API probada 10/10 con `reference_reader` y escrituras rechazadas (`42501`) |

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

## Rol de carga habilitado (2026-12-08)

//NUEVO

La carga habitual usa el rol PostgreSQL `reference_loader`; su usuario de conexión en el
Session pooler es `reference_loader.gletzbwuvmwjkmoufmyj`. Se estableció una contraseña
exclusiva. Guardarla en el documento privado o gestor de contraseñas; no registrarla aquí.
Las migraciones conservan su conexión administrativa separada.

Evidencia operativa ejecutada por José Luis y compartida en esta sesión:

- Login con contraseña como `reference_loader`: `SELECT current_user` confirmó la identidad.
- Rol con `LOGIN`; sin `SUPERUSER`, `CREATEDB`, `CREATEROLE`, `REPLICATION` ni `BYPASSRLS`.
- Permisos comprobados: USAGE en `reference`, SELECT en `country`, INSERT en
  `country_snapshot` y UPDATE de `country.alpha2`.
- Restricciones comprobadas: sin DELETE ni TRUNCATE en `country`, sin CREATE en el schema
  `reference` y sin membresía en `reference_owner`.
- `release.cli diff`: Locales v2 y Regions v1 SIN DIFF (no ofrecen esa operación);
  Countries v1, Currencies v1 y Units v1 NO-OP; integridad INTEGRO; código 0.
- `release.cli incorporate`: Locales v2, Regions v1, Countries v1, Currencies v1 y
  Units v1 NO-OP; integridad INTEGRO; código 0. Cinco archivos verificados contra
  los SHA-256 de `index.json`.

Esta prueba confirma conexión, controles de permisos enumerados y ejecución del release ya
incorporado. No ejercitó una carga con cambios ni constituye una auditoría exhaustiva de
todos los permisos. La comprobación del tag local de PREP no formó parte de esta evidencia.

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

**1. Conexiones separadas.** Las URLs no contienen contraseñas. Para cargar:

```powershell
$env:REFERENCE_DATABASE_URL = 'postgresql://reference_loader.gletzbwuvmwjkmoufmyj@aws-0-sa-east-1.pooler.supabase.com:5432/postgres?sslmode=require'
```

**2. Migraciones (solo si corresponde).** Requieren la contraseña administrativa de
`postgres`, distinta de la del loader. No usar esta URL para cargar catálogos.

```powershell
$env:REFERENCE_MIGRATION_DATABASE_URL = 'postgresql://postgres.gletzbwuvmwjkmoufmyj@aws-0-sa-east-1.pooler.supabase.com:5432/postgres?sslmode=require'
$env:REFERENCE_MIGRATION_ROLE = 'reference_owner'
& '.venv\Scripts\python.exe' -c "import os, getpass, subprocess, sys; os.environ['PGPASSWORD'] = getpass.getpass('Clave de postgres para migraciones: '); subprocess.run([sys.executable, '-m', 'alembic', 'upgrade', 'head'], check=True); subprocess.run([sys.executable, '-m', 'alembic', 'current'], check=True)"
```

//NUEVO

`REFERENCE_MIGRATION_ROLE=reference_owner` requiere el soporte de `migrations/env.py` de este
cambio. Alembic ejecuta `SET ROLE reference_owner` en su conexión antes de cualquier DDL:
los objetos nuevos quedan a nombre del dueño, aunque el pooler autentique como `postgres`.
No usar `PGOPTIONS` para seleccionar el rol. Si el usuario no puede asumirlo, la migración falla
antes de crear objetos. Sin la variable se conserva el comportamiento previo para otros entornos.
En una base nueva, el administrador prepara el rol, el schema y la extensión `btree_gist`
antes de migrar; no ampliar los permisos del loader para hacerlo.

`alembic current` tiene que mostrar `(head)`. El proceso Python y sus hijos reciben la
contraseña; al terminar no queda en el entorno de PowerShell.

**3. Contraseñas fuera del historial.** Los siguientes comandos piden la contraseña de
`reference_loader` con `getpass`, sin mostrarla, y la pasan por `PGPASSWORD` únicamente
al proceso Python y sus hijos. No pegar la contraseña como comando ni enviarla al asistente
de Warp. Repetir la entrada en cada ejecución. No imprimir el entorno.

**4. Vista previa del release.** No escribe nada en la base.

```powershell
& '.venv\Scripts\python.exe' -c "import os, getpass, subprocess, sys; os.environ['PGPASSWORD'] = getpass.getpass('Clave de reference_loader: '); resultado = subprocess.run([sys.executable, '-m', 'gi_common_reference.release.cli', 'diff', r'D:\proyectos\gi-common-reference-prep\catalogs']); sys.exit(resultado.returncode)"
```

**5. Carga.** Revisar la vista previa y el tag de PREP antes de ejecutar.

```powershell
& '.venv\Scripts\python.exe' -c "import os, getpass, subprocess, sys; os.environ['PGPASSWORD'] = getpass.getpass('Clave de reference_loader: '); resultado = subprocess.run([sys.executable, '-m', 'gi_common_reference.release.cli', 'incorporate', r'D:\proyectos\gi-common-reference-prep\catalogs']); sys.exit(resultado.returncode)"
```

**Catálogos del release** ([`operacion.md`](operacion.md), §13): `subdivisions` es obligatorio desde
009, así que un release sin él (como el tag original v1.0.0) sale con código 2 y no escribe nada.
El snapshot de Subdivisions v1 se incorporó aparte desde el índice de PREP con PR #11 y ya está
cargado en gi-dev; `timezones` es opcional hasta que PREP lo publique: si falta, se avisa y aparece
`OMITIDO`. Antes de cargar un release que incluya `timezones`, migrar la base (paso 2; `0007`).

Al final muestra `RESUMEN` y `RESULTADO`. Así se interpreta:

| `RESULTADO` | Qué significa |
|---|---|
| `OK (código 0)` | Todo quedó cargado. `NO-OP` = ya estaba cargado, no cambió nada. |
| código 1 | Un catálogo fue `RECHAZADO`: muestra cuál y por qué. Los catálogos anteriores quedan cargados; se corrige y se vuelve a ejecutar (lo ya cargado da `NO-OP`). |
| código 2 | Error de conexión, de archivos o de `sha256`. No se escribió nada. |

**6. Limpiar la terminal.**

```powershell
Remove-Item Env:PGPASSWORD, Env:REFERENCE_DATABASE_URL, Env:REFERENCE_MIGRATION_DATABASE_URL, Env:REFERENCE_MIGRATION_ROLE -ErrorAction SilentlyContinue
```

## Comprobar el estado desde el navegador

En Supabase → **SQL Editor** (solo lectura):

```sql
select
  (select version_num from reference.alembic_version)                 as migracion,
  (select max(snapshot_version) from reference.locale_snapshot)       as locales,
  (select max(snapshot_version) from reference.region_snapshot)       as regions,
  (select max(snapshot_version) from reference.country_snapshot)      as countries,
  (select max(snapshot_version) from reference.subdivision_snapshot)  as subdivisions,
  (select max(snapshot_version) from reference.currency_snapshot)     as currencies,
  (select max(snapshot_version) from reference.unit_snapshot)         as units,
  (select count(*) from reference.country)                            as paises,
  (select count(*) from reference.subdivision)                        as subdivisiones,
  (select count(*) from reference.subdivision_coverage)              as coberturas;
```

## Problemas conocidos (Supabase y Warp)

| Síntoma | Causa | Solución |
|---|---|---|
| `fe_sendauth: no password supplied` | En Warp, `Read-Host` no recibe lo pegado y la contraseña queda vacía. | Usar los comandos con `getpass` y `PGPASSWORD` dentro de Python (pasos 2–5). |
| Aparecen `>` y la terminal no responde | Se pegaron varias líneas juntas y quedó una comilla o un paréntesis abierto. | `Ctrl+C` o pestaña nueva (`Ctrl+T`); pegar de a una línea. |
| `permission denied for schema reference` | `postgres` no hereda los permisos de `reference_owner`. | Una vez, como `postgres`: `grant reference_owner to postgres with inherit true, set true;` (ya aplicado en gi-dev). |
| `PGOPTIONS="-c role=…"` no cambia el rol | El pooler de Supabase descarta esa opción. | No usarlo; usar el `grant` de arriba. |
| SQL Editor: `Unable to reach the server` | Falla momentánea del panel. | Reintentar, o ejecutar el SQL desde la terminal. |
| La sugerencia de Warp «Use the provided password…» | Es el asistente de IA de Warp. | No aceptarla: le enviaría la contraseña. |
| Panel «Last migration: No migrations» | Ese dato es de las migraciones propias de Supabase, no de las de este repositorio. | Ignorarlo; usar `alembic current`. |

## Propietarios unificados

//NUEVO

José Luis ejecutó una transacción que cambió a `reference_owner` el dueño de las tablas,
la vista y las funciones de `reference` que pertenecían a `postgres`. El schema ya pertenecía
a `reference_owner`. La consulta posterior sobre las relaciones de tipos r/p/v/m/S/f y todas
las rutinas devolvió `relaciones_pendientes = 0` y `rutinas_pendientes = 0`.
La versión del servidor consultada fue `17.6`.

Después se repitió `release.cli incorporate` con `reference_loader`: Locales v2, Regions v1,
Countries v1, Currencies v1 y Units v1 dieron NO-OP; integridad INTEGRO y código 0.
La ejecución se verificó sobre el release existente; no ejercitó una carga de datos nuevos
ni sustituye las pruebas de permisos de escritura y de lectura de la API.

Para prevenir la recurrencia, aplicar este cambio de Alembic y usar
`REFERENCE_MIGRATION_ROLE=reference_owner` en las migraciones de gi-dev. La prueba ejecutada por José Luis sobre `541db1b` verificó nueve casos (unitarios e integración):
`9 passed`. En PostgreSQL descartable, un login sin membresía no pudo asumir el rol; con la
membresía pudo migrar y todos los objetos comprobados quedaron a nombre de `reference_owner`.
La prueba no ejercitó la migración mediante el pooler de gi-dev en ese momento; el 2026-12-26
la ruta se ejecutó en gi-dev para aplicar `0006` desde `0005` con
`REFERENCE_MIGRATION_ROLE=reference_owner`, y todos los objetos de `reference` quedaron con dueño
`reference_owner` (evidencia en `acceptance/subdivisions/gi-dev/`). La revisión del cambio de
Alembic corresponde al PR que lo introdujo.

## Actualización de PostgreSQL y restauración de prueba

//NUEVO

El panel de gi-dev confirmó la actualización de `17.6.1.166` a `17.12.0.002`.
La consulta posterior en gi-dev devolvió PostgreSQL 17.12, migración 0005, 249 países y
0 filas en `country_currency_integrity_violation`. Después del upgrade, `release.cli incorporate`
con `reference_loader` verificó los cinco snapshots, devolvió cinco NO-OP, integridad INTEGRO
y código 0. La prueba NO-OP no ejercitó escritura de datos nuevos.

Antes de actualizar se exportaron roles, estructura y datos en archivos privados mediante
Supabase CLI. Posteriormente se restauraron en una base Supabase local aislada. La consulta
local confirmó migración 0005, 249 países, 5 regiones, 17 subregiones, 176 monedas,
50 unidades y 0 filas en la vista de integridad. La carga usó
`session_replication_role=replica`, por lo que esa operación no verifica las restricciones
y triggers deshabilitados durante la carga. Estas comprobaciones no prueban recuperación
completa de servicios, configuraciones, objetos de Storage, secretos o claves de cifrado.

## Pendientes de verificación

- La ruta `REFERENCE_MIGRATION_ROLE=reference_owner` ya se ejecutó en gi-dev para `0006`; `0007`
  de Time Zones no se aplicó. No hay otra verificación pendiente de esta ruta para REFE-11.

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
