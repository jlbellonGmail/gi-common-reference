# Aceptación de incorporación real — Administrative Subdivisions PREP v1 (REFE-11)

Verifica la incorporación del snapshot mundial aprobado de PREP en REFERENCE usando la CLI
real, PostgreSQL 16 descartable local (testcontainers) y la API real. **No importa a Supabase
remoto ni es aceptación de producción**; tampoco modifica contratos, perfil, identidades ni
código de producto.

## Fuente verificada

- PREP `develop` = merge del PR #11: `cc731586c74add7f74746126b1def9c3fb22dc6d`
  (`Merge pull request #11 from jlbellonGmail/feature/006-administrative-subdivisions`).
- Snapshot: `catalogs/subdivisions/subdivision-snapshot.v1.json` (v1).
- SHA-256 del archivo: `sha256:904ee3e365128238f12269d7bb607198d14a75aab28096e342a8d16ca46985ec`.
- `content_digest`: `sha256:c0d42fa6058630d8474527bc2bbdb29f3986a93f0c384c19a20194996ff74386`.
- Datos: 2767 subdivisiones, 5534 nombres (`en` y `es`, 2767 cada uno), 0 alias, 0
  recodificaciones, 0 reasignaciones, 0 conflictos sin resolver; cobertura de 249 países:
  156 `complete`, 93 `not_applicable`, 0 `pending`; perfil de selección v1; Countries v1;
  `valid_from = 2026-01-01`, todas `active`, `valid_to = null`.
- La cobertura, países e identidades se contrastaron contra el snapshot Countries v1, el
  snapshot Locale v2, el schema publicado/empaquetado y el perfil v1 empaquetado.

## Cómo reproducir

El runner no duplica snapshots: lee un export/checkout de PREP en modo solo lectura. Para
fijar exactamente el commit fuente:

```powershell
$prep = "$env:TEMP\prep-cc73158"
New-Item -ItemType Directory -Force -Path $prep | Out-Null
git -C D:\proyectos\gi-common-reference-prep archive cc731586c74add7f74746126b1def9c3fb22dc6d catalogs |
    tar -x -C $prep
python tools/acceptance/subdivisions_prep_v1_acceptance.py --prep $prep `
    --prep-commit cc731586c74add7f74746126b1def9c3fb22dc6d
```

El runner fija versión, SHA-256 y `content_digest` aprobados de Locales v2, Regions v1,
Countries v1 y Subdivisions v1; si cualquiera cambia en el export, falla antes de tocar la
base.

Requiere Docker ya en ejecución (el proyecto usa `postgres:16-alpine` con testcontainers en
127.0.0.1) y las dependencias `.[dev]`. El contenedor es efímero; no se inicia ni modifica
ningún contenedor ajeno.

## Resultado ejecutado (2026-12-25)

- `alembic upgrade head`: PASS.
- Dependencias `locales v2`, `regions v1`, `countries v1`: `INCORPORADO` con la CLI real de
  cada catálogo.
- `diff` de Subdivisions antes de incorporar: `DIFF snapshot_version=1: 8550 cambio(s)` =
  2767 subdivisiones + 5534 nombres + 249 coberturas; sin cambios en `diff` posteriores.
- `incorporate` Subdivisions v1: `INCORPORADO`, 2767 nuevas, 249 coberturas.
- Estado persistido: 1 snapshot, 2767 subdivisiones activas, 5534 nombres, 0 alias, 249
  coberturas (156 `complete` / 93 `not_applicable`), 0 recodificaciones; digest persistido
  coincide con el aprobado.
- Segunda incorporación: `NO-OP snapshot_version=1 ya incorporado`; estado persistido
  idéntico antes/después (huellas de las 6 tablas) y `diff` posterior `NO-OP`.
- Snapshot inválido (`snapshot_version=2`, categoría `department` en `AE-AJ`, digest
  recalculado): `RECHAZADO` exit 1, `CA-4` "categoría 'department' excluida por el perfil de
  AE"; estado de las 6 tablas idéntico antes/después. El rechazo ocurre en la validación previa
  a escribir; el rollback de un fallo producido a mitad de escrituras está cubierto por las
  pruebas de integración de la spec 009, no por este runner.
- API real con `reference_reader`: 19/19 consultas PASS — listado mundial (total 2767),
  cobertura `complete` AR/US/TW/NA y vacío `not_applicable` PR/AQ, búsqueda sin acento
  `cordoba` con homónimos AR-X/ES-CO, código `ar-b`, detalle con `es` y fallback `fr → en`,
  `resolve`, cobertura vigente e histórica, errores 404/422, POST 405.
- **Re-ejecución tras integrar `origin/develop`:** merge de `c8d4c11` (PR #22 Time Zones,
  migración 0007) en `76c0b4f`; el runner real volvió a dar PASS con los mismos conteos y
  19/19 consultas API, y las 50 pruebas dirigidas dieron 50 passed. La evidencia `01` registra
  el HEAD `76c0b4f` del árbol integrado al ejecutar.

## Evidencia

`evidence/`:

- `01-environment.txt`: Python, HEAD de REFERENCE al ejecutar, commit de PREP declarado,
  SHA-256 del runner, paquetes y resultado.
- `02-integrity.json`: hashes/digests del índice y del snapshot, schema, conteos, cobertura,
  categorías, locales y overrides del perfil.
- `03-commands.json`: comandos reales, exit codes y salidas (el `diff` completo se resume por
  conteos y SHA-256 de su salida).
- `04-results.json`: resultados de cada control, estado persistido y huellas de tablas.
- `05-http-transcripts.json`: las 19 consultas HTTP con estado y respuesta/síntesis.
- `06-manifest-sha256.txt`: SHA-256 de los archivos 01–05.

## Límites declarados

- No se ejecutó importación a Supabase remoto (`gi-dev` ni producción), ni release, tags o
  merge del PR a `develop` (sí se integró `origin/develop` en la rama).
- No se mide aquí el objetivo p95 con el volumen mundial real; la medición sintética de la
  spec 009 permanece como referencia y no se presenta como benchmark de producción.
- Este runner no sustituye las pruebas dirigidas de la suite de REFERENCE; se ejecutan por
  separado y se registran en `specs/009-administrative-subdivisions/status.md`.
