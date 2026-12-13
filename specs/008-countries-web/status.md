# Status 008 — Pantalla de consulta de Países

Estado vivo y verificable (AGENTS.md). El estado sale de este archivo, `tasks.md`, git y los comandos citados.

- Rama: `feature/008-countries-web` · base `develop` `66a0bef` (001–007 mergeadas) · AI-NATIVE CLI v4.0.1
- Merge: decisión humana (PR a `develop`). No cambia la API, los contratos, las migraciones ni los datos.
- Design System: tarballs de `gi-design-system` commit `97e3543` (rama `feature/design-03-cierre-web`, árbol limpio), `web/vendor/gi-design-system/provenance.json`.

## Gates
- `node .ai-native/ai-native.mjs sdd validate 008-countries-web`: PASS (nivel normal).
- Regresión del repositorio (Python sin cambios): `pytest tests/unit tests/contract` → 2793 passed; `ruff check .` y `ruff format --check .` → PASS.
- `node .ai-native/ai-native.mjs status --check` → PASS. Antes hubo que ejecutar `sync` del release fijado: el estado activo se registra por ruta en la caché del usuario, y el worktree es una ruta nueva. El árbol no cambió.
- `l3 --base origin/develop --require-base --cache ~/.ai-native/cache` (13/12/2026, venv descartable con Python 3.14) → todos los controles PASS o NOT_APPLICABLE, salvo `product`, que sigue en **FAIL**:
  - Antes fallaba en la instalación: el perfil `python-service` ejecuta `python -m pip install . -r requirements-dev.txt` y ese archivo nunca existió (tampoco en `develop` `66a0bef`). Se agregó `requirements-dev.txt`, que remite a los extras `dev` de `pyproject.toml` con `constraints.txt`; la instalación del perfil ahora termina bien.
  - Ahora falla en las pruebas: `pytest -q` exit SIGTERM. L3 corta a los 10 min (fijo en v4.0.1 y v4.0.2; el lock no lo configura) y la suite completa tarda 32 min 35 s en esta estación.
  - La suite completa, ejecutada sin ese límite con la instalación del perfil: 3608 passed, 7 failed.
    - 5 fallan solo porque el perfil instala el paquete sin `-e`: la CLI busca `docs/dependency-graph.json` junto al paquete instalado. Con la instalación editable de `docs/desarrollo.md` pasan (5/5). `requirements-dev.txt` no puede forzar `-e`: pip rechaza `.` y `-e .` juntos.
    - 2 fallan también con la instalación editable (`test_cross_module_acceptance::test_09…` y `test_currency_acceptance::test_09…`): en Windows la salida de las CLI hijas no se decodifica con la misma codificación con la que se escribió. Es código de producto ajeno a 008 y no se corrige aquí.
  - Para cerrar `product` hace falta una decisión fuera de 008: un límite de tiempo configurable o un comando de prueba acotado en el perfil (AI-NATIVE), y CI Python en Linux para este repositorio, que hoy no tiene.

## Evidencia por task (12–13/12/2026; Windows 11 y CI Linux, Node 26.12.1)

Revisión independiente (agente reviewer, solo lectura) sobre `cb3a4d1`: CHANGES_REQUESTED, sin bloqueantes. Los hallazgos importantes y los menores aplicables se corrigieron en `c7c6706` y en el commit siguiente: ver la tabla final.

### T1 — contrato, fuente y búsqueda (done)
- `npm test` → 27/27 PASS en local y en CI Linux.
  - Contrato contra `contracts/*-api.v1.openapi.json`: 7 pruebas. Encontraron que `Region.code` y `Subregion.code` admiten `null` y el cliente se corrigió.
  - Fuente y búsqueda: 7 pruebas.
  - Proxy: 7 pruebas.
  - Artefacto: 6 pruebas.

### T2 — artefacto, build y servidor (done)
- `verify-vendor --installed` → PASS. Verifica:
  - que `SHA256SUMS` lista exactamente los tres paquetes;
  - el sha256 de cada tarball;
  - que el lockfile y `node_modules/.package-lock.json` estén fijados al sha512 de cada tarball;
  - que los paquetes estén instalados y no sean enlaces;
  - que la procedencia sea `97e3543` con el árbol limpio.
- `test/vendor.test.ts` prueba cada camino de fallo de CA-6: tarball alterado, sin listar, lista parcial o vacía, procedencia inválida, lockfile o instalación de otro tarball, paquete ausente, enlazado o de otra versión.
- Proxy: lista blanca, cookies solo hacia branding, 503 sin branding, CSP y `nosniff`. Traversal codificado (`%2f`, `%5c`, `%2e%2e`) y `%zz` dan 404; un upstream cortado da 502.

### T3 — pantalla y marca (done)
- Verificada en navegador contra los servicios reales (T4 `[REAL]`) y con sesión simulada (T4 `[SIMULADO]`).
- Los manejadores se registran antes de la primera carga.
- Los filtros de la URL valen solo para la primera carga.
- «Limpiar filtros» conserva el tema.
- Foco a un control visible tras iniciar sesión o reintentar.
- Una falla del tema GI no detiene el catálogo.
- Regiones inactivas nombran a los países inactivos sin ofrecerse como filtro.

### T4 — navegador y CI (done)
- `npx playwright test` `[SIMULADO]` en Chromium, Firefox y WebKit: 14 pruebas por navegador; 41 PASS y 1 omitida, local y en CI Linux (ver run abajo).
  - axe WCAG 2.2 AA en datos (claro y oscuro), vacío, error, formulario de inicio de sesión y sesión iniciada.
  - Teclado y reflow a 320 px.
  - Error con reintento y foco, y respuesta fuera de contrato.
  - Filtros e idioma.
  - Sesión con tenant sin marca.
- **Omisión declarada.** Firefox 1572 (build de Playwright) cierra el proceso de la página («Page crashed») mientras axe evalúa los estados de error y de sesión iniciada.
  - Se reproduce en Windows y en CI Linux.
  - Bisección: lo disparan seis reglas ARIA de axe (aria-allowed-attr, aria-conditional-attr, aria-prohibited-attr, label-content-name-mismatch, nested-interactive y target-size) sobre los controles del formulario de filtros.
  - El mismo marcado pasa axe en el estado de datos en Firefox, y en todos los estados en Chromium y WebKit.
  - Solo se omite la ejecución de axe en esos dos estados en Firefox: la prueba de error queda omitida y la de sesión ejecuta sus comprobaciones funcionales sin axe. No hay reintentos.
- Las pausas del loopback de la estación Windows causaron timeouts en algunas corridas locales. Una sonda de control lo midió en paralelo. En CI no ocurre.
- `npm run e2e:real` `[REAL]` → 4/4 PASS sobre `c7c6706`, contra la API de Reference (release PREP v1.0.0 incorporado, `INTEGRO`) y el servicio de branding sobre Supabase gi-dev:
  - CA-1: 249 países, snapshot de la API y AR = «Argentina» en `es` y `en`.
  - CA-2: Américas + «América Latina y el Caribe». `region_id` y `subregion_id` se envían, el conteo coincide con la API y cada fila respeta el filtro.
  - CA-3:
    - Con admin.b, la revisión activa se refleja en `data-gi-brand-revision`.
    - Al publicar una nueva revisión de B, la pantalla la muestra.
    - viewer.a conserva la marca de A y recibe 403 al tema de B.
    - El rollback a la revisión previa se refleja.
    - Si algo falla, la revisión de prueba se restaura en `finally`.
  - Sin membresía: tema GI y mismo catálogo.
  - Sin configuración, `e2e:real` falla en lugar de omitirse.
- CI Linux `.github/workflows/web.yml`:
  - Run 49041235870 sobre `da0d7c3`: 19/19 y 27/27 PASS.
  - Run 49060837581 sobre `c7c6706`: 27/27 unitarias; 40 PASS y 2 FAIL por el cierre de Firefox, que motivó la omisión declarada.
  - El run final se cita en el PR.
- `npm run typecheck` (TypeScript estricto) → PASS en local y en CI.

### T5 — documentación (done)
- `web/README.md`: uso, pruebas, `[SIMULADO]`/`[REAL]` y licencias. También el reemplazo por GI DataGrid: renderizador, marcado de la tabla y su llamada en `main.ts`.
- Licencias verificadas en `node_modules`: esbuild MIT, TypeScript Apache-2.0, Playwright Apache-2.0, axe-core MPL-2.0, @types/node MIT, Inter OFL-1.1. Sin costos adicionales.

### Hallazgos de la revisión y su resolución
| Hallazgo | Resolución |
| --- | --- |
| Filtros de URL reaplicados | Corregido + prueba |
| Handlers tras el primer await | Corregido |
| Limpiar filtros y tema | Corregido + prueba |
| Foco tras login o reintento | Corregido + pruebas |
| Falla del tema GI deja la pantalla muerta | Corregido |
| Verificación del artefacto solo por versión | sha512 + pruebas de fallo (CA-6) |
| axe solo en el estado de datos | axe en error, vacío y login (Firefox: omisión declarada) |
| Regiones inactivas como «Sin traducción» | Corregido + prueba |
| L3 `product` | Instalación corregida (`requirements-dev.txt`); sigue FAIL por el límite de 10 min y causas ajenas a 008 (ver Gates) |
| `e2e:real` verde sin ejecutar | Corregido |
| Rollback fuera de `finally` | Corregido |
| `%zz` → 500, UUID en mayúsculas, upstream cortado | Corregidos + pruebas |
| README de DataGrid | Precisado |
| CI duplicado en `feature/**` | Retirado el push en ramas de feature |

## Pendientes declarados
- No se corrigieron (menores): logo oscuro (`logo/dark`) no se usa; el cuerpo usa la familia de `body-md` (Geist) y solo se distribuye Inter, así que cae a la sans-serif del sistema; acciones de CI fijadas por tag y no por SHA.
- Si el Design System cambia `packages/` antes de su merge, hay que regenerar los tarballs con `npm run pack:consumer -- --out <web/vendor/gi-design-system>` y reinstalarlos. Después de `97e3543` no hubo cambios en `packages/`.
- La aceptación `[REAL]` no corre en CI porque necesita la API con el release incorporado y el servicio de branding con usuarios de prueba. Se ejecuta según `web/README.md`.
