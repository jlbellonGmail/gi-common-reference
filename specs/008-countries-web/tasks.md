# Tasks 008 — Pantalla de consulta de Países

- [x] **T1. Contrato, fuente de datos y búsqueda.** RF-1, RF-2, RF-3, RF-4, RF-6, RF-7, CA-5
  - Done when: (archivos: `web/src/countries/{contract,source,columns,search}.ts`, `web/test/{contract,source}.test.ts`) cada campo leído y cada parámetro enviado existe en el OpenAPI publicado con el tipo esperado; una respuesta fuera de contrato se rechaza entera; los UUID y códigos inválidos no salen del cliente; la búsqueda ignora mayúsculas y diacríticos.

- [x] **T2. Artefacto del Design System, build y servidor.** RF-9, RF-12, CA-6
  - Done when: (archivos: `web/vendor/gi-design-system/*`, `web/scripts/{verify-vendor,build,serve}.mjs`, `web/package.json`, `web/package-lock.json`, `web/test/serve.test.ts`) los tarballs coinciden con `SHA256SUMS` y su procedencia es un commit limpio del Design System; el build falla si un tarball no coincide o si un paquete es un enlace; el proxy rechaza rutas, métodos y parámetros fuera de la lista blanca y no pasa cookies a Reference.

- [x] **T3. Pantalla, marca y textos.** RF-5, RF-8, RF-10, RF-11
  - Done when: (archivos: `web/src/{main,brand,i18n}.ts`, `web/src/countries/table.ts`, `web/src/{index.html,app.css}`) la tabla es semántica y de solo consulta; el conteo y el snapshot se anuncian; con sesión se aplica la revisión publicada del tenant (artefactos verificados por el motor) y su logo; sin sesión, sin membresía o con la marca no disponible se usa el tema GI y la pantalla lo informa.

- [x] **T4. Pruebas de navegador y CI Linux.** RF-11, RF-13, CA-1, CA-2, CA-3, CA-4
  - Done when: (archivos: `web/e2e/*.ts`, `web/playwright*.config.ts`, `.github/workflows/web.yml`) la suite `[SIMULADO]` pasa en Chromium, Firefox y WebKit; la aceptación `[REAL]` pasa contra la API con el release PREP incorporado y el servicio de branding de gi-dev; el workflow ejecuta en Linux todo lo que no necesita servicios.

- [x] **T6. Control `product` de AI-NATIVE: instalación del perfil y pruebas Python en Linux.** (fuera de los RF de la pantalla; requisito del gate L3 del repositorio)
  - Done when: (archivos: `requirements-dev.txt`, `.github/workflows/python.yml`, `specs/008-countries-web/status.md`) la instalación del perfil `python-service` termina bien; `pytest -q` corre en Linux con el perfil fijado y con el propuesto, con cada falla atribuida a su causa; `status.md` informa `product` como FAIL mientras el gate falle.

- [x] **T5. Documentación y estado.** RF-13
  - Done when: (archivos: `web/README.md`, `README.md`, `.gitattributes`, `.gitignore`, `specs/008-countries-web/status.md`) uso, pruebas, datos `[SIMULADO]`/`[REAL]` y forma de reemplazar la tabla por GI DataGrid documentados; evidencia en `status.md`.
