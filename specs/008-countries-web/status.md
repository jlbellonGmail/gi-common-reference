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
  - Ahora falla en las pruebas: `pytest -q` exit SIGTERM. L3 corta a los 10 min (fijo en v4.0.1 y v4.0.2; el lock no lo configura) y la suite completa tarda 32 min 35 s en esta estación Windows. Sin ese corte, con la instalación del perfil: 3608 passed, 7 failed en Windows (5 por la instalación sin `-e`; 2 por la codificación de la salida de CLI hijas en Windows, código ajeno a 008).
- CI Linux `.github/workflows/python.yml` (13/12/2026; diagnóstico, **no** es el gate): la instalación del perfil y `pytest -q`, con la release de AI-NATIVE del lock en la caché y `origin/develop` (requisitos de `docs/desarrollo.md`). Run 49099817090 sobre `da7c56d`:
  - perfil **v4.0.1** (el fijado): 3610 passed, **5 failed** en 8 min 46 s. Son las 5 de `tests/integration/test_release_incorporation.py`: instalado sin `-e`, la CLI busca `docs/dependency-graph.json` junto al paquete. Este job queda en rojo a propósito: es el estado real del control con el perfil fijado.
  - perfil **propuesto** (jlbellonGmail/ai-native#200: `pip install -e . -r requirements-dev.txt`, con `-e .[dev]`): **3615 passed**, 0 failed, en 6 min 07 s.
  - Las 2 fallas de codificación de Windows no ocurren en Linux.
- Para cerrar `product`: aprobar y publicar el cambio de plataforma (ai-native#200: instalación editable de `python-service` y `productTimeoutMinutes` desde el lock base), adoptarlo aquí con `ai-native upgrade` cambiando `requirements-dev.txt` a `-e .[dev]` en el mismo PR, y, si hiciera falta margen en estaciones lentas, fijar `productTimeoutMinutes` en un PR posterior. En Linux la suite entra en los 10 min por defecto (6-9 min medidos), con poco margen.

## Evidencia por task (12–13/12/2026; Windows 11 y CI Linux, Node 26.12.1)

Revisión independiente (agente reviewer, solo lectura) sobre `cb3a4d1`: CHANGES_REQUESTED, sin bloqueantes. Los hallazgos importantes y los menores aplicables se corrigieron en `c7c6706` y en el commit siguiente. Segunda revisión independiente sobre `f149b77` (13/12/2026): CHANGES_REQUESTED, sin bloqueantes (1 HIGH, 3 MEDIUM, 3 LOW), corregidos en `3f95e80`, `da7c56d` y `3ef8731`. Tercera, del delta hasta `9471b7b`: CHANGES_REQUESTED (2 MEDIUM: runs sin citar y causa del fallo de WebKit afirmada; 3 LOW), corregida en `a8d0668`. Cuarta, del PR completo sobre `fbc53c7`: CHANGES_REQUESTED, sin HIGH (1 MEDIUM: excepción de Firefox no reflejada en CA-4; 7 LOW), corregida en `5cf0571`; su verificación dio APPROVED con 4 LOW, corregidos en el commit siguiente. Ver la tabla final.

### T1 — contrato, fuente y búsqueda (done)
- `npm test` → 30/30 PASS en local (28 en CI Linux run 49118511919 sobre `a8d0668`; la cuarta revisión sumó las de Host no loopback y CSP de los temas).
  - Contrato contra `contracts/*-api.v1.openapi.json`: 7 pruebas. Encontraron que `Region.code` y `Subregion.code` admiten `null` y el cliente se corrigió.
  - Fuente y búsqueda: 7 pruebas.
  - Proxy: 10 pruebas.
  - Artefacto: 6 pruebas.

### T2 — artefacto, build y servidor (done)
- `verify-vendor --installed` → PASS. Verifica:
  - que `SHA256SUMS` lista exactamente los tres paquetes;
  - el sha256 de cada tarball;
  - que el lockfile y `node_modules/.package-lock.json` estén fijados al sha512 de cada tarball;
  - que los paquetes estén instalados y no sean enlaces;
  - que la procedencia sea `97e3543` con el árbol limpio.
- `test/vendor.test.ts` prueba cada camino de fallo de CA-6: tarball alterado, sin listar, lista parcial o vacía, procedencia inválida, lockfile o instalación de otro tarball, paquete ausente, enlazado o de otra versión.
- Proxy: lista blanca, cookies solo hacia branding, 503 sin branding, CSP y `nosniff`. Traversal codificado (`%2f`, `%5c`, `%2e%2e`) y `%zz` dan 404 sobre un build de fixture con un secreto junto a `dist` (antes, sin build, la prueba no verificaba nada); un upstream que rechaza la conexión da 502 (el corte a mitad del cuerpo tiene manejo en `forward`, sin prueba propia). Un POST de sesión de otro sitio (Origin, Sec-Fetch-Site) o sin JSON da 403, y un Host que no es loopback (DNS rebinding) da 421; ninguno llega a branding. Los archivos de tema llevan siempre una CSP propia con `sandbox`. Un parámetro heredado del prototipo (`constructor`, `__proto__`) se rechaza y no da 500.

### T3 — pantalla y marca (done)
- Verificada en navegador contra los servicios reales (T4 `[REAL]`) y con sesión simulada (T4 `[SIMULADO]`).
- Los manejadores se registran antes de la primera carga.
- Los filtros de la URL valen solo para la primera carga.
- «Limpiar filtros» conserva el tema.
- Foco a un control visible tras iniciar sesión o reintentar.
- Una falla del tema GI no detiene el catálogo.
- Regiones inactivas nombran a los países inactivos sin ofrecerse como filtro.
- Un filtro cambiado durante la primera carga ya no deja vacías las listas de región y subregión: se vuelven a pedir mientras falten para el idioma (prueba `[SIMULADO]` que falla sin el cambio).

### T4 — navegador y CI (done)
- `npx playwright test` `[SIMULADO]` en Chromium, Firefox y WebKit: 16 pruebas por navegador: 47 PASS y 1 omitida en el CI Linux run 49199976827 sobre `4f93b30`. Antes, run 49100861642 sobre `9471b7b`: 44 PASS y 1 omitida.
  - axe WCAG 2.2 AA en datos (claro y oscuro), vacío, error, formulario de inicio de sesión y sesión iniciada.
  - Teclado y reflow a 320 px.
  - Error con reintento y foco, y respuesta fuera de contrato.
  - Filtros e idioma.
  - Sesión con tenant sin marca, y un logout que el servicio no pudo cerrar (se informa; la sesión sigue a la vista). Esta última falla sin el aviso y pasa con él.
- **Excepción de CA-4, aceptada por José Luis para esta entrega (13/12/2026).** Firefox 1572 (build de Playwright) cierra el proceso de la página («Page crashed») mientras axe evalúa los estados de error y de sesión iniciada.
  - **Pendiente en Firefox** (sin verificar en ese navegador):
    - axe completo en el estado de error (se omite su ejecución);
    - en el estado de sesión iniciada, seis reglas: aria-allowed-attr, aria-conditional-attr, aria-prohibited-attr, label-content-name-mismatch, nested-interactive y target-size.
  - **Pasó en Firefox:** axe con todas las reglas WCAG 2.2 AA en datos (claro), modo oscuro, vacío y formulario de inicio de sesión; en sesión iniciada, todas las demás reglas; y todas las pruebas funcionales (teclado, reflow a 320 px, error con reintento, contrato, filtros, idioma, sesión y logout fallido).
  - **Pasó en Chromium y WebKit:** todo lo anterior, incluidos axe completo en el estado de error y las seis reglas con sesión iniciada. Salvedad: WebKit informó `color-contrast` intermitente en el estado de error (ver abajo).
  - Para cerrarlo: repetir con una versión de Firefox de Playwright que no se cierre y quitar la excepción.
  - Se reproduce en Windows y en CI Linux.
  - Bisección regla por regla (13/12/2026, 70 reglas, Windows local, script temporal no versionado; observación del autor): cada una de seis reglas de axe (aria-allowed-attr, aria-conditional-attr, aria-prohibited-attr, label-content-name-mismatch, nested-interactive y target-size) lo dispara sola.
  - El mismo marcado pasa axe en el estado de datos en Firefox, y en todos los estados en Chromium y WebKit.
  - Con sesión iniciada, Firefox ahora corre todas las demás reglas WCAG 2.2 AA, seleccionadas por nombre (3/3 corridas locales en Windows; el CI Linux lo corre desde `5cf0571`). En el estado de error sigue cerrándose (3/3 locales) aun sin esas seis reglas, mientras que las mismas reglas en una página nueva del mismo estado no lo cierran (observación del autor, script no versionado): ahí se omite solo la ejecución de axe en Firefox. No hay reintentos.
- Las pausas del loopback de la estación Windows causaron timeouts en algunas corridas locales (de nuevo el 13/12: 19 `page.goto` vencidos en una corrida completa local, en pruebas no tocadas). La evidencia de los tres navegadores es el CI Linux.
- WebKit informó una vez `color-contrast` en el estado de error (run 49099817078 sobre `da7c56d`, mismo código web que pasó en `3f95e80`). Causa no demostrada; hipótesis: la página sin tema todavía (el catálogo y el motor de tema cargan en paralelo) o un color a mitad de una transición de 150 ms. Todas las pruebas de axe esperan ahora una página asentada: tema aplicado (`data-gi-brand-revision` en `#app`, que `brand.ts` pone en todos los caminos), fuentes cargadas y ninguna animación en curso. Es la espera de un estado, no un reintento. Local, un worker: 11 PASS y 1 omitida. Volvió a ocurrir una vez, con la espera ya incorporada (run 49132499749 sobre `5cf0571`, 1 nodo); en local, 15 de 15 corridas de WebKit sin violaciones. La aserción informa ahora el nodo, los colores y la razón. Tercera ocurrencia (run 49194099417 sobre `2bc38f1`, cambio solo de documentación): `#retry` con texto blanco sobre `#eeacb4`, razón 1,87. **Medido:** `#eeacb4` no es ningún token. Es GI Crimson (`#c8102e`) con α ≈ 0,29 sobre el fondo de la alerta (`#fdeceb`), con el mismo α en los tres canales (0,283, 0,291 y 0,291, dentro de la cuantización de 8 bits). `.gi-button` solo transiciona `background-color` y `border-color`, así que el texto ya estaba en su blanco final. **Causa más probable, inferida y no medida:** el botón estaba a mitad de la transición de 150 ms de transparente (sin tema) a Crimson, y la espera miró antes de que WebKit informara esa transición. Ajuste de la espera, no un reintento: el puntero se mueve a la esquina superior izquierda, lejos de los controles; se renderizan dos cuadros después de aplicar el tema y no queda ninguna animación en curso ni pendiente (`4f93b30`; el movimiento del puntero, en `67eca14`). **La corrección no está verificada empíricamente:** el fallo nunca se reprodujo en local (15/15 antes; después, `--grep axe` en WebKit con un worker, 4 pruebas —datos, error, oscuro y login— × 3 repeticiones, 12/12, que no distingue nada) y un CI verde es una sola muestra. Cualquier recurrencia la reabre.
- `npm run e2e:real` `[REAL]` → 4/4 PASS sobre `c7c6706`, de nuevo 4/4 el 13/12/2026 sobre `3f95e80` con la demo conjunta y el rol de la API de marca acotado a branding (`gi_branding_runtime`), 4/4 sobre `5cf0571` (Host solo loopback, CSP de temas y aviso de logout) con gi-core/007, y 4/4 sobre `a8d0668` tras rotar la contraseña de esa API y aplicar la identidad atada a la sesión de Auth (gi-core/006 del Design System, `550830d`), contra la API de Reference (release PREP v1.0.0 incorporado, `INTEGRO`) y el servicio de branding sobre Supabase gi-dev:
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
  - Run 49098090241 sobre `3f95e80` y run 49100861642 sobre `9471b7b`: 28/28 unitarias, 44 PASS y 1 omitida en navegadores. El run final se cita en el PR.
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
| axe solo en el estado de datos | axe en error, vacío y login (Firefox: excepción de CA-4) |
| Regiones inactivas como «Sin traducción» | Corregido + prueba |
| L3 `product` | Instalación corregida (`requirements-dev.txt`); sigue FAIL (ver Gates). CI Linux `python.yml`: v4.0.1 con 5 fallas, propuesto en verde |
| `python.yml` sin `origin/develop` ni caché de AI-NATIVE (2.ª revisión, HIGH) | Historial completo, release del lock en la caché, `GH_TOKEN` para las attestations |
| `status.md`, plan y tasks sin el CI Python (2.ª, MEDIUM) | Actualizados (T6) |
| Listas de región vacías tras un filtro durante la carga (2.ª, MEDIUM) | Corregido + prueba que falla sin el cambio |
| Prueba de estáticos vacía sin build (2.ª, MEDIUM) | Build de fixture con secreto junto a `dist` |
| CSRF de login/logout (2.ª, LOW) | 403 a POST de otro sitio o sin JSON + prueba |
| `python.yml`: matriz en `run`, nombre «product», credenciales (2.ª, LOW) | `PROFILE` por env, «pytest», `persist-credentials: false` |
| Procedencia del vendor (2.ª, LOW) | Límite documentado en `web/README.md` |
| `e2e:real` verde sin ejecutar | Corregido |
| Rollback fuera de `finally` | Corregido |
| `%zz` → 500, UUID en mayúsculas, upstream cortado | Corregidos + pruebas |
| README de DataGrid | Precisado |
| CI duplicado en `feature/**` | Retirado el push en ramas de feature |
| Runs sin citar y causa de WebKit afirmada (3.ª, MEDIUM) | Runs con conteos; causa como hipótesis; axe sobre página asentada |
| Excepción de Firefox fuera de CA-4 (4.ª, MEDIUM) | CA-4 la declara; con sesión, Firefox corre axe sin las seis reglas; en error se omite |
| Subregiones inactivas ofrecidas tras cambiar de región (4.ª, LOW) | Solo las activas + prueba que falla sin el cambio |
| Parámetro `constructor`/`__proto__` → 500 (4.ª, LOW) | `Object.hasOwn` + prueba |
| Temas sin CSP propia (4.ª, LOW) | CSP con `sandbox` siempre + prueba |
| DNS rebinding hacia branding (4.ª, LOW) | Host solo loopback (421) + prueba |
| Conteos y redacción de `status.md` (4.ª, LOW) | Corregidos |
| T6 fuera de la spec (4.ª, LOW) | RF-14 |
| Procedencia del vendor si se reescribe la rama del DS (4.ª, LOW) | Pendiente declarado abajo |
| Logout que no cierra la sesión en Auth (DS) | La pantalla avisa si no se pudo cerrar y conserva la sesión para reintentar |
| Verificación de la cuarta (APPROVED, 4 LOW): «reglas ARIA», bisección sin artefacto, logout fallido sin prueba, `axe-core` no declarado | «reglas de axe»; bisección declarada como observación; prueba `[SIMULADO]` del logout fallido; `axe-core` 4.14.1 fijado como devDependency |

## Pendientes declarados
- No se corrigieron (menores): logo oscuro (`logo/dark`) no se usa; el cuerpo usa la familia de `body-md` (Geist) y solo se distribuye Inter, así que cae a la sans-serif del sistema; acciones de CI fijadas por tag y no por SHA.
- Si el Design System cambia `packages/` antes de su merge, hay que regenerar los tarballs con `npm run pack:consumer -- --out <web/vendor/gi-design-system>` y reinstalarlos. Después de `97e3543` solo cambió `packages/branding` (rol de la API acotado, identidad atada a la sesión), que no está vendorizado.
- `provenance.json` cita `97e3543`, un commit de una rama del Design System todavía sin merge. Para que siga siendo rastreable, el PR #3 del Design System debe integrarse sin squash ni rebase (merge commit), o hay que regenerar el vendor desde el commit integrado.
- `python.yml`, perfil v4.0.1, queda en rojo a propósito mientras `product` falle. `develop` no tiene protección de rama ni checks requeridos (consultado el 13/12/2026), así que no bloquea el merge; si se vuelve requerido, decidir si esa pata pasa a `continue-on-error`.
- La aceptación `[REAL]` no corre en CI porque necesita la API con el release incorporado y el servicio de branding con usuarios de prueba. Se ejecuta según `web/README.md`.
