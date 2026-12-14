# 008-countries-web — Pantalla de consulta de Países con el GI Design System

- **Estado:** aprobada para implementación autónoma (encargo del responsable, 2026-12-12: «construí la pantalla de Países en el consumidor real GI-COMMON-REFERENCE; consumí `GET /v1/countries` mediante su contrato existente e instalá el paquete o artefacto del Design System; tabla accesible de solo consulta, con búsqueda y filtros básicos; consumo de la API estable para que DESIGN-07 sustituya la tabla por GI DataGrid»); merge = decisión humana.
- **Tipo:** Feature de interfaz web, de solo lectura. **No cambia la API, los contratos, las migraciones ni los datos.**
- **Depende de:** `003-countries` (contrato `contracts/countries-api.v1.openapi.json`), `002-regions-subregions` (nombres de región y subregión para los filtros), `001-locales` (resolución de `locale_id`). Del GI Design System (repositorio `gi-design-system`, DESIGN-03 E4): `@gi/tokens`, `@gi/theme-engine` y `@gi/components` 0.1.0 como tarballs verificados; marca del tenant publicada por su servicio de branding (E3).
- **Nivel SDD:** normal.

## Contexto y objetivo

GI-COMMON-REFERENCE expone catálogos globales por HTTP y no tenía interfaz. DESIGN-03 (E4) exige que el Design System se consuma como paquete real en un módulo GI. 008 agrega `web/`: una pantalla de consulta de Países que usa la API pública existente tal como la usaría cualquier consumidor y el Design System instalado, con la marca publicada del tenant activo. Los datos de Países son globales; la marca y las preferencias pertenecen al tenant de la sesión.

## Usuarios

- **Usuario de un tenant GI:** consulta países, los busca y filtra; ve la interfaz con la marca de su tenant.
- **Responsable humano / mantenedor:** abre la demo y decide el merge.
- **DESIGN-07 (GI DataGrid):** reemplazará el renderizador de la tabla sin cambiar la fuente de datos ni los identificadores de columna.

## Requisitos (EARS)

- RF-1. La pantalla SHALL obtener los países solo con `GET /v1/countries` y los parámetros de su contrato (`status`, `region_id`, `subregion_id`, `locale_id`); SHALL NOT usar parámetros inexistentes ni leer la base de datos.
- RF-2. La pantalla SHALL resolver `locale_id` con `GET /v1/locales/by-code/{code}` para el idioma de la interfaz (`es`, `en`) y mostrar `name` y `official_name` en ese locale; IF el catálogo no tiene traducción (`null`), THEN SHALL indicarlo y no inventar un nombre.
- RF-3. La pantalla SHALL ofrecer filtros de estado (activos, inactivos, todos), región y subregión. Región y subregión SHALL salir de `GET /v1/regions` y `GET /v1/subregions` y la subregión SHALL limitarse a la región elegida.
- RF-4. La pantalla SHALL ofrecer una búsqueda de texto local sobre nombre, nombre oficial, alpha-2, alpha-3, código numérico y código de llamada, sin distinguir mayúsculas ni diacríticos, porque el contrato no define un parámetro de búsqueda.
- RF-5. La tabla SHALL ser semántica (`table`, `caption`, `th scope="col"`) y de solo consulta: sin altas, ediciones ni bajas. Cada columna SHALL tener un identificador estable (`name`, `official_name`, `alpha2`, `alpha3`, `numeric_code`, `calling_code`, `region`, `subregion`, `status`).
- RF-6. La fuente de datos (cliente del contrato, filtros y búsqueda) SHALL estar separada del renderizador de la tabla, de modo que GI DataGrid pueda reemplazar solo el renderizador.
- RF-7. IF una respuesta falla, no es JSON o no cumple la forma del contrato, THEN la pantalla SHALL mostrar un error accesible con opción de reintentar y SHALL NOT mostrar datos parciales.
- RF-8. La cantidad de resultados SHALL anunciarse en una región viva; la versión de snapshot del catálogo SHALL mostrarse.
- RF-9. La interfaz SHALL usar `@gi/tokens`, `@gi/theme-engine` y `@gi/components` instalados desde los tarballs de `web/vendor/gi-design-system/`, verificados contra su `SHA256SUMS`; SHALL NOT importar fuentes del Design System ni enlazar su workspace.
- RF-10. WHEN hay una sesión con tenant, la pantalla SHALL cargar la revisión de marca publicada de ese tenant (manifiesto activo y artefactos verificados por el motor) y su logo; IF no hay sesión o la marca no está disponible, THEN SHALL usar el tema GI incluido en `@gi/tokens` e informarlo.
- RF-11. La pantalla SHALL cumplir WCAG 2.2 AA en sus estados (carga, datos, vacío, error), operarse con teclado y adaptarse a 320 px de ancho sin desplazamiento horizontal de la página.
- RF-12. El servidor de la pantalla SHALL actuar como proxy de solo lectura hacia la API de Reference (lista blanca de rutas `GET` y parámetros del contrato) y como proxy acotado de la sesión y los temas del servicio de branding; SHALL NOT exponer otras rutas.
- RF-13. Las pruebas con datos simulados SHALL identificarse como `[SIMULADO]`; la aceptación SHALL usar el catálogo real (release PREP incorporado) e identificarse como `[REAL]`.
- RF-14. (Requisito del repositorio, no de la pantalla; agregado el 13/12/2026 para el gate L3 de AI-NATIVE.) El repositorio SHALL ejecutar en CI Linux la instalación del perfil `python-service` y `pytest -q`, y SHALL informar el control `product` como FAIL mientras falle; ese CI es diagnóstico y no reemplaza al gate.

## Criterios de aceptación

- CA-1. `[REAL]` Con el release PREP v1.0.0 incorporado, la pantalla muestra los 249 países de `status=all` y la versión de snapshot de la API; `AR` aparece como «Argentina» en `es` y «Argentina» en `en`.
- CA-2. `[REAL]` Filtrar por la región Américas y una de sus subregiones hace que cada fila tenga esa región y subregión, y la URL de la API incluye `region_id`/`subregion_id`.
- CA-3. `[REAL]` Con sesión de un tenant de prueba, la pantalla aplica la revisión publicada de su marca (atributo `data-gi-brand-revision` igual a la revisión activa del servicio de branding) y, tras publicar otra revisión, al recargar muestra la nueva.
- CA-4. `[SIMULADO]` Teclado, axe WCAG 2.2 AA sin violaciones en claro y oscuro, reflow a 320 px, error de API con reintento, respuesta incompleta rechazada, nombre sin traducción indicado, estado inactivo y búsqueda sin diacríticos, en Chromium, Firefox y WebKit. Excepción declarada y aceptada por José Luis para esta entrega (13/12/2026; detalle de lo pendiente en `status.md`): Firefox 1572 de Playwright cierra la página con seis reglas de axe; con sesión iniciada corre todas las demás reglas WCAG 2.2 AA, y en el estado de error se omite la ejecución de axe en Firefox. Esas reglas y ese estado se verifican en Chromium y WebKit sobre el mismo marcado.
- CA-5. Las pruebas unitarias verifican que cada campo y parámetro que usa el cliente existe en el OpenAPI publicado con el tipo esperado.
- CA-6. El build falla si un tarball no coincide con `SHA256SUMS` o si un paquete `@gi/*` instalado es un enlace.

## Casos límite

- Ningún snapshot incorporado (`snapshot_version: null`, `data: []`): estado vacío, no error.
- `region_id` o `subregion_id` nulos en un país: la celda muestra «Sin región»/«Sin subregión».
- El catálogo real v1 no tiene países inactivos: ese filtro se prueba con datos simulados.

## No objetivos

- Grilla configurable, orden múltiple, vistas guardadas, exportación (DESIGN-07 y DESIGN-09).
- Shell, menú, navegación y selector de tenant definitivos (DESIGN-04 a DESIGN-06).
- Cambios en la API o en los contratos; edición de catálogos.
- Despliegue productivo de la interfaz.
