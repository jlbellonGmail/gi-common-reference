# Plan 008 — Pantalla de consulta de Países

- **Estado:** approved (2026-12-12, derivado de la spec; mismo alcance)
- **Spec:** [spec.md](spec.md)
- **Perfil:** `python-service` (el módulo `web/` es TypeScript sin dependencias en tiempo de ejecución fuera del Design System)

## Precondición

`feature/008-countries-web` parte de `develop` `66a0bef` (001–007 mergeadas).

## Diseño

| Pieza | Archivo | Responsabilidad |
| --- | --- | --- |
| Contrato | `web/src/countries/contract.ts` | Tipos de `Country`, `Region`, `Subregion`, `Locale` y sus sobres, y validadores de forma. |
| Fuente de datos | `web/src/countries/source.ts` | `CountriesSource`: `countries(query)`, `regions(localeId)`, `subregions(localeId, regionId)`, `localeId(code)`. Solo `GET` del contrato; rechaza respuestas incompletas. Es la interfaz que DESIGN-07 conserva. |
| Columnas | `web/src/countries/columns.ts` | Identificadores estables, etiqueta i18n y accesor de cada columna. |
| Búsqueda | `web/src/countries/search.ts` | Filtro local sin mayúsculas ni diacríticos. |
| Renderizador | `web/src/countries/table.ts` | Tabla semántica provisional; recibe filas y columnas. DESIGN-07 la sustituye. |
| Marca | `web/src/brand.ts` | Sesión del servicio de branding, manifiesto activo del tenant, `createThemeEngine`, logo con `loadAsset`, fallback GI. |
| Pantalla | `web/src/main.ts`, `index.html`, `app.css`, `i18n.ts` | Composición, filtros, estados y textos `es`/`en`. |
| Build | `web/scripts/build.mjs` | Verifica `SHA256SUMS`, exige paquetes instalados (no enlaces), empaqueta con esbuild, copia CSS de componentes, tema GI, fuente Inter (OFL-1.1) y licencias. |
| Servidor | `web/scripts/serve.mjs` | Estáticos con CSP estricta; proxy `GET` con lista blanca hacia Reference; proxy acotado de sesión y temas hacia branding. |
| Pruebas | `web/test/*.test.ts`, `web/e2e/*.spec.ts` | Unitarias y de contrato (Node), `[SIMULADO]` en tres navegadores, `[REAL]` contra los servicios reales. |
| CI | `.github/workflows/web.yml` | Linux: instalación con lockfile, typecheck, unitarias, build y Playwright `[SIMULADO]` en tres navegadores. |
| CI Python (control `product`) | `.github/workflows/python.yml`, `requirements-dev.txt` | Linux: la instalación del perfil `python-service` de AI-NATIVE y `pytest -q`, con el perfil fijado (v4.0.1) y con el propuesto en jlbellonGmail/ai-native#200. Diagnóstico: no es el gate L3 (RF-14). |

## Decisiones

- D1. Sin parámetro de búsqueda en el contrato: la búsqueda es local sobre la respuesta filtrada por la API (RF-4). No se propone cambio de contrato.
- D2. El Design System no tiene registro ni release publicada: se vendorizan sus tarballs de `npm pack` con `SHA256SUMS` y `provenance.json` (commit de origen). El lockfile fija su integridad `sha512`.
- D3. La marca llega por el servicio de branding de E3 (sesión Supabase, membresías de core) a través del proxy de `web/scripts/serve.mjs`; Países sigue siendo global y no recibe `tenant_id`.
- D4. Licencias: dependencias de ejecución solo del Design System y `@fontsource-variable/inter` (OFL-1.1). Desarrollo: esbuild (MIT), TypeScript (Apache-2.0), Playwright (Apache-2.0), axe-core (MPL-2.0, no se distribuye).
