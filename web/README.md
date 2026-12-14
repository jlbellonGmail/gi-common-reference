# Pantalla de Países (spec 008)

Primera pantalla de GI-COMMON-REFERENCE que consume el GI Design System. Es una consulta de solo lectura del catálogo global de países: `GET /v1/countries`, con su contrato publicado en `contracts/countries-api.v1.openapi.json`. Tiene búsqueda local, filtros de estado, región y subregión, idioma `es`/`en` y la marca publicada del tenant de la sesión.

- Datos: solo la API pública de Reference. Nunca se lee la base. El servidor de la pantalla reenvía únicamente las rutas `GET` y los parámetros del contrato (`scripts/serve.mjs`). Los países son globales: nunca se envía un tenant a Reference.
- Design System: `@gi/tokens`, `@gi/theme-engine` y `@gi/components` 0.1.0 se instalan desde los tarballs de `vendor/gi-design-system/`. Esos tarballs se generaron con `npm run pack:consumer` del Design System y se verifican contra `SHA256SUMS` y `provenance.json`, que registra el commit de origen y un árbol limpio. El build falla si un tarball no coincide o si un paquete instalado es un enlace. Límite: `SHA256SUMS` y `provenance.json` viven en este mismo repositorio, así que prueban integridad (lo instalado es lo versionado aquí), no origen; la procedencia la garantiza la revisión del PR que actualiza `vendor/`.
- Marca: la sesión y los temas publicados vienen del servicio de branding de DESIGN-03 E3, a través de un proxy acotado (sesión, login/logout y temas; nada que edite una marca). El login y el logout solo se aceptan desde la propia pantalla: JSON, Sec-Fetch-Site same-origin y Origin igual a `http://<Host>`. El servidor escucha solo en loopback y rechaza con 421 un Host que no lo sea (DNS rebinding). Detrás de HTTPS o de un proxy que reescriba Host hay que adaptar ambas comprobaciones; hoy el servidor solo se usa en la demo local. Los archivos de tema se sirven siempre con una CSP propia con `sandbox`. Si el servicio de branding no logra cerrar la sesión en Auth, la pantalla lo informa y la sesión sigue abierta para reintentar. Sin sesión, o si la marca no está disponible, se usa el tema GI de `@gi/tokens` y la pantalla lo dice.
- Reemplazo por GI DataGrid (DESIGN-07): la fuente (`source.ts`), las columnas estables (`columns.ts`) y la búsqueda (`search.ts`) no cambian. Se sustituye el renderizador `src/countries/table.ts`, junto con el marcado de la tabla en `index.html` (`#table-region`, `#countries`) y su llamada en `main.ts` (`render()`, `aria-busy`).
- Licencias: no hay costo adicional. La única fuente de terceros que se distribuye es Inter (OFL-1.1, en `dist/licenses/`). Las herramientas de desarrollo (esbuild, TypeScript, Playwright y axe-core) son MIT, Apache-2.0 o MPL-2.0 y no se distribuyen.

## Uso

```sh
cd web
npm ci
npm run build
GI_REFERENCE_URL=http://127.0.0.1:55480 GI_BRANDING_URL=http://127.0.0.1:4174 npm run serve   # http://127.0.0.1:4180/countries/
```

Para la demo conjunta, con Reference y el catálogo real, la marca de gi-dev y esta pantalla, usar este comando desde el GI Design System:

```sh
node scripts/demo/countries.mjs --web <ruta>/gi-common-reference/web    # imprime la URL y dónde están los usuarios de prueba
```

## Pruebas

| Comando | Qué prueba | Datos |
|---|---|---|
| `npm test` | Campos y parámetros contra el OpenAPI publicado, rechazo de respuestas fuera de contrato, búsqueda y lista blanca del proxy | `[SIMULADO]` y contratos reales |
| `npm run typecheck` | Tipos (TypeScript estricto) | — |
| `npx playwright test` | Estados, filtros, idioma, error y reintento, vacío, teclado, axe WCAG 2.2 AA en claro y oscuro, y reflow a 320 px, en Chromium, Firefox y WebKit | `[SIMULADO]` |
| `npm run e2e:real` | CA-1 a CA-3: 249 países reales, filtros contra la API, revisión publicada de la marca, nueva publicación, restauración y aislamiento entre tenants | `[REAL]` |

La aceptación `[REAL]` necesita `GI_REFERENCE_URL` (API con el release PREP incorporado), `GI_BRANDING_URL` (servicio de branding, variante GI core) y `GI_E3_USERS`. Esta última es la ruta del `test-users.json` de los tenants de prueba E3, con usuarios ficticios. Las contraseñas no se imprimen. La prueba CA-3 publica una revisión del Tenant B de prueba y luego restaura la anterior.

CI Linux: `.github/workflows/web.yml` ejecuta el artefacto, los tipos, `npm test`, el build y la suite `[SIMULADO]` en los tres navegadores.
