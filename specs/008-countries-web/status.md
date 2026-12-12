# Status 008 — Pantalla de consulta de Países

Estado vivo y verificable (AGENTS.md). El estado sale de este archivo, `tasks.md`, git y los comandos citados.

- Rama: `feature/008-countries-web` · base `develop` `66a0bef` (001–007 mergeadas) · AI-NATIVE CLI v4.0.1
- Merge: decisión humana (PR a `develop`). No cambia la API, los contratos, las migraciones ni los datos.
- Design System: tarballs de `gi-design-system` commit `97e3543` (rama `feature/design-03-cierre-web`, árbol limpio), `web/vendor/gi-design-system/provenance.json`.

## Gates
- `node .ai-native/ai-native.mjs sdd validate 008-countries-web`: PASS (nivel normal).
- Regresión del repositorio (Python sin cambios): `pytest tests/unit tests/contract` → 2793 passed; `ruff check .` y `ruff format --check .` → PASS.
- `node .ai-native/ai-native.mjs status --check` → PASS. Antes hubo que ejecutar `sync` del release fijado: el estado activo se registra por ruta en la caché del usuario, y el worktree es una ruta nueva. El árbol no cambió.
- `l3 --base origin/develop --require-base --cache ~/.ai-native/cache` → todos los controles PASS o NOT_APPLICABLE, salvo `product`:
  - Resultado: FAIL, «setup `python -m pip install --quiet . -r requirements-dev.txt` exit 1».
  - Causa: el perfil `python-service` espera `requirements-dev.txt`, que nunca existió en este repositorio (tampoco en `develop` `66a0bef`). Es preexistente y ajeno a 008, y no se corrige aquí porque está fuera de alcance.
  - Las pruebas de producto equivalentes sí se ejecutaron (línea anterior).

## Evidencia por task (ejecutada el 12/12/2026, Windows 11, Node 26.12.1)

### T1 — contrato, fuente y búsqueda (done)
- `npm test` → 19/19 PASS. Incluye 7 pruebas de contrato contra `contracts/*-api.v1.openapi.json`. Encontraron que `Region.code` y `Subregion.code` admiten `null` en el contrato, y el cliente se corrigió en consecuencia.

### T2 — artefacto, build y servidor (done)
- `node scripts/verify-vendor.mjs --installed` → PASS: 3 tarballs, commit `97e354320210`, paquetes instalados y no enlaces.
- `npm run build` → OK desde los paquetes instalados (`dist/build-info.json` registra los sha256 y el commit).
- Proxy: 5 pruebas `[SIMULADO]` en `test/serve.test.ts`, que cubren la lista blanca, las cookies solo hacia branding y el 503 sin branding.

### T3 — pantalla y marca (done)
- Verificada en navegador contra los servicios reales (ver T4 `[REAL]`).

### T4 — navegador y CI (done localmente; CI Linux en el PR)
- `npx playwright test` `[SIMULADO]` → 27/27 PASS: 9 pruebas por navegador en Chromium, Firefox y WebKit, con 2 workers.
  - Durante la corrida, una sonda de control registró 2 pausas del loopback de esta estación, sin fallos.
  - En corridas anteriores, las pausas medidas de 10 a 30 s causaron timeouts. No se agregaron reintentos.
- Firefox 1572 en Windows cerraba la página (`Page crashed`, reproducido 3/3) cuando `focus()` o `evaluate` corrían inmediatamente después de axe en la misma prueba. Axe en modo oscuro y el recorrido con teclado quedaron como pruebas separadas, y cada una pasa 3/3.
- `npm run e2e:real` `[REAL]` → 4/4 PASS contra la API de Reference (127.0.0.1:55480, release PREP v1.0.0 incorporado, `INTEGRO`) y el servicio de branding sobre Supabase gi-dev (variante GI core):
  - CA-1: 249 países, snapshot de la API, AR = «Argentina» en `es` y `en`.
  - CA-2: Américas + «América Latina y el Caribe». La URL enviada lleva `region_id`/`subregion_id`, el conteo coincide con la API y cada fila tiene esa región y subregión.
  - CA-3:
    - Con admin.b, `data-gi-brand-revision` es igual a la revisión activa.
    - Se publica una nueva revisión del Tenant B de prueba y la pantalla la muestra.
    - viewer.a sigue con la marca de A y recibe 403 al tema de B.
    - Al restaurar la revisión anterior (rollback), la pantalla vuelve a ella.
    - El catálogo no cambia.
  - Sin membresía: tema GI y mismo catálogo.
- `.github/workflows/web.yml`: resultado en el PR.

### T5 — documentación (done)
- `web/README.md` (uso, pruebas, `[SIMULADO]`/`[REAL]`, reemplazo por GI DataGrid y licencias) y referencia desde `README.md`.
- Licencias verificadas en `node_modules`: esbuild MIT, TypeScript Apache-2.0, Playwright Apache-2.0, axe-core MPL-2.0, @types/node MIT e Inter OFL-1.1. Los paquetes del Design System son propios de GI. No hay costos adicionales de licencias.

## Pendientes declarados
- Si el Design System cambia `packages/` antes de su merge, hay que regenerar los tarballs con `npm run pack:consumer -- --out <web/vendor/gi-design-system>` y reinstalarlos. Después de `97e3543` no hubo cambios en `packages/`.
- La aceptación `[REAL]` no corre en CI porque necesita la API con el release incorporado y el servicio de branding con usuarios de prueba. Se ejecuta según `web/README.md`.
