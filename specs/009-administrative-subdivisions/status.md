# Status 009 — Administrative Subdivisions (REFE-08)

Estado vivo y verificable. El estado real sale de este archivo, `tasks.md`, git y los
comandos citados. **No hay aceptación de producción ni release** en esta etapa: la entrega
original de REFERENCE validó con fixtures sintéticos; la incorporación del snapshot mundial
PREP v1 se verificó localmente (REFE-11) y en Supabase `gi-dev` (sección Cierre en Supabase
gi-dev), sin tocar producción ni otros entornos.

- **Rama / worktree:** `feature/009-administrative-subdivisions` en
  `D:\proyectos\worktrees\gi-common-references\feature-009-administrative-subdivisions`
  (creada desde `develop` `66a0bef`).
- **Perfil:** José Luis, responsable técnico y aprobador humano. Modo: ejecución autónoma
  acotada. Modelo de sesión observable: DeepSeek V4.1 Flash 1214 (predeterminado del
  entorno); esfuerzo predeterminado (no se activó high).
- **Commits de la entrega:** `0e971b2` (implementación), `26b4c02` (hallazgos ronda 1),
  `49eb8c5` (cobertura todas retiradas + consulta histórica), `900bd46` (desempate por locale
  efectivo + prueba histórica), `e73b431` (índice de búsqueda denormalizado + `QueryContext`
  + p95 con concurrencia 4), `53cbce8` (guardas de pruebas cerradas para sexto catálogo/0006).
- **Commits probados / revisados:** suite completa verde sobre `53cbce8` (**3662 passed**);
  re-ejecución completa posterior sobre `85b66f8` (idéntico en código a `53cbce8`, solo
  documentación) dio **3661 passed + 1 fallo transitorio ajeno de socket en Units**,
  re-ejecutado aislado **1 passed** (ver abajo). Código/migración/contratos revisados
  independientemente en `e73b431` (**APPROVED**); el delta de solo-pruebas `53cbce8` también
  fue revisado independientemente (**APPROVED**). El commit final posterior es únicamente de
  documentación de cierre (`status.md` y cuerpo del PR); no cambia código, migración,
  contrato ni pruebas.
- **Alcance:** catálogo global `subdivisions`, perfil de selección v1, cobertura, alias,
  contratos read-only `/v1/subdivisions*` (incluida cobertura histórica por
  `snapshot_version`), snapshot PREP v1, migración 0006, grafo y aceptación con fixtures.

## Gates e hitos

- H1 brief/spec/plan/tasks/perfil/grafo: **PASS** (`sdd validate 009-administrative-subdivisions` PASS, nivel normal).
- H2 migración 0006 y fronteras: **PASS** (integración subdivisions, runbook/migración y arquitectura/fronteras pasan en la suite completa).
- H3 dominio/snapshot/digest: **PASS** (`tests/unit/subdivisions`: 15 passed; snapshot contract: 5 passed; incluye admisión A/B/C/D, perfil por país, reasignación y cobertura todas retiradas).
- H4 incorporación/lector/CLI: **PASS** (integración subdivisions: 6 passed; aceptación CLI/atómica/consumidor/cobertura histórica/p95: 5 passed).
- H5 API/composición/contratos: **PASS** (`tests/contract/test_subdivisions_api.py`: 12 passed; OpenAPI publicado = generado = servido; cobertura histórica y errores estables).
- H6 aceptación con fixtures + transversal: **PASS** (42 pruebas dirigidas de 009; aceptación transversal 006+009: 29 passed; suite completa: **3662 passed**).
- H7 documentación/revisión independiente/cierre: **PASS en lo ejecutado**; gate humano final y merge **PENDING / HITL de José Luis**.
- `hitl --base develop`: **PASS** estructural, riesgo **high**, `human_gate: required` — la aprobación humana final y el merge NO son del agente.
- Revisión independiente: **APPROVED** en el estado final de código/pruebas (subagente
  `reviewer` separado, solo lectura; rondas abajo). El primer intento con el modelo
  configurado `kimi-k2.7-code` falló por modelo no disponible; se usó el modelo de la
  sesión DeepSeek V4.1 Flash 1214 sin cambiar de proveedor.

## Evidencia técnica ejecutada (2026-12-17/18, local Windows + Docker Postgres 16)

- **Suite completa (corrida base, 2026-12-18):** `pytest -q -p no:cacheprovider` sobre
  `53cbce8` → **3662 passed, 0 failed, 0 errors** en 2297,26 s (38:17), 4 warnings conocidos
  (`PytestAssertRewriteWarning` por plugins de aceptación, `StarletteDeprecationWarning` y
  un `UserWarning` esperado del guard de red).
  - Nota de secuencia: una ejecución previa de la suite sobre `e73b431` dio 3659 passed y 3
    failed, todos ellos guardas de pruebas cerradas de 004/005 que asumían head `0005`/
    allowlist previa al sexto catálogo; se corrigieron solo pruebas en `53cbce8` (pinned a
    `0005` para el downgrade de 0005 y allowlist explícita `spec_009_test_updates`) y la
    suite completa volvió a ejecutarse íntegra sobre `53cbce8` con 3662 passed.
- **Re-ejecución completa (2026-12-23, cierre previo a aprobación humana) sobre `85b66f8`:**
  `pytest -q -p no:cacheprovider` → **3661 passed, 1 failed**, 4 warnings, 8650,07 s
  (2:24:10; host con carga externa alta).
  - Único fallo: `tests/acceptance/test_units_acceptance.py::test_11_the_published_contract_and_error_shapes_ca15`
    con `ConnectionResetError [WinError 10054]` al leer la respuesta de un `PUT /v1/units`
    contra el uvicorn de aceptación. Es un fallo transitorio de socket en una prueba de
    Units (ajena a 009 y sin cambios en su ruta/contrato; el dispatch de Subdivisions ya
    estaba presente en la corrida verde de `53cbce8`).
  - Re-ejecución aislada del caso: **1 passed** en 105,56 s. `85b66f8` solo difiere de
    `53cbce8` en `status.md` (documentación); no hay cambios de código, migración, contrato
    ni pruebas desde la corrida completa verde. No se amplió alcance ni se tocó Units.
- Pruebas dirigidas de 009 sobre el estado final:
  `tests/unit/subdivisions` (15), `tests/contract/test_subdivision_snapshot_contract.py` (5),
  `tests/contract/test_subdivisions_api.py` (12), `tests/integration/subdivisions` (6),
  `tests/acceptance/test_subdivisions_acceptance.py` (5), runbook/migración (9) → todas PASS
  (42 + 9).
- Aceptación transversal 006+009 (6 catálogos, head `0006`): **29 passed** (registrada en la
  corrida previa a la última optimización; la suite completa final incluye los 29 casos).
- `ruff format --check .` / `ruff check .`: **PASS**; `mypy` strict: **PASS**
  (`Success: no issues found in 314 source files`).
- `node .ai-native/ai-native.mjs sdd validate 009-administrative-subdivisions`: **PASS**.
- p95 búsqueda (fixture sintética, 1.015 subdivisiones, 2 locales, ~1.015 alias, 4 hilos
  concurrentes, 200 solicitudes, warmup concurrente 20, lector `reference_reader`, Postgres
  16 local): última medición **p95 ≈ 96,53 ms / mediana 47,93 ms / max 135,41 ms**; ejecución
  previa **p95 ≈ 60,87 ms**. Detalle y límites en `acceptance/subdivisions/README.md`.

## Incorporación real PREP v1 (REFE-11, 2026-12-25)

- **Rama / worktree:** `feature/refe-11-subdivisions-prep-v1` en
  `D:\proyectos\worktrees\gi-common-reference\feature-refe-11-subdivisions-prep-v1`,
  creada desde `develop` `ebdfd1916156765f3d0448532e985063817e0862`; PR #23.
- **Integración de develop:** merge de `origin/develop`
  `c8d4c11270f63e9c72461034f603a4eaefea9ca8` (PR #22 Time Zones, migración 0007) en
  `76c0b4f93e20cac2b38bdbd34807a8713e87f74a`; sin conflictos. Runner real y pruebas
  dirigidas re-ejecutados PASS sobre el árbol integrado.
- **Fuente:** PREP `develop`, merge del PR #11
  `cc731586c74add7f74746126b1def9c3fb22dc6d`; snapshot
  `catalogs/subdivisions/subdivision-snapshot.v1.json` con SHA-256 de archivo
  `sha256:904ee3e365128238f12269d7bb607198d14a75aab28096e342a8d16ca46985ec` y
  `content_digest`
  `sha256:c0d42fa6058630d8474527bc2bbdb29f3986a93f0c384c19a20194996ff74386`.
- **Integridad verificada:** 2767 subdivisiones, 5534 nombres (`en`/`es`, 2767 cada uno),
  0 alias, 0 recodificaciones/reasignaciones, 249 coberturas (156 `complete`, 93
  `not_applicable`, 0 `pending`), Countries v1 (249 países), Locale v2, perfil v1 y schema
  publicado/empaquetado equivalentes. Sin discrepancias con los datos informados.
- **Ejecución real:** `tools/acceptance/subdivisions_prep_v1_acceptance.py` con PostgreSQL
  16 descartable local (testcontainers), migración `alembic upgrade head` (head 0007 tras
  integrar develop), dependencias Locales v2 / Regions v1 / Countries v1 y CLI real de
  Subdivisions. Resultado PASS (re-ejecutado sobre `76c0b4f`):
  `diff` 8550 cambios (2767 subdivisiones + 5534 nombres + 249 coberturas),
  `incorporate` `INCORPORADO`, estado persistido exacto, segunda incorporación `NO-OP` con
  huellas de las 6 tablas idénticas, snapshot inválido (`snapshot_version=2`, `department`
  en `AE-AJ`) rechazado sin cambios (`CA-4`, exit 1, estado idéntico; validación previa a
  escrituras, el rollback de fallo tardío lo cubren las pruebas de integración) y 19/19
  consultas API reales PASS. Evidencia en `acceptance/subdivisions/prep-v1/evidence/`.
- **Pruebas dirigidas:** 50 passed (0 failed) en
  `tests/unit/subdivisions`, `tests/contract/test_subdivision_snapshot_contract.py`,
  `tests/contract/test_subdivisions_api.py`, `tests/integration/subdivisions`,
  `tests/acceptance/test_subdivisions_acceptance.py` y `tests/integration/test_runbook.py`;
  re-ejecutadas sobre el árbol integrado (602,96 s, 1 warning conocido). `ruff check`,
  `ruff format --check`, `mypy` (353 archivos) y `sdd validate` 009/010 PASS.
- **Límites:** no se importó a Supabase remoto ni se hizo release, tag o merge del PR a
  `develop` (sí se integró `origin/develop` en la rama); la aceptación de producción y la
  aprobación humana del PR quedan pendientes.

## Cierre en Supabase gi-dev (REFE-11, 2026-12-26)

- **Destino verificado:** proyecto `gi-dev` (`gletzbwuvmwjkmoufmyj`), Session pooler
  `aws-0-sa-east-1.pooler.supabase.com:5432`, base `postgres`, PostgreSQL 17.12, TLS
  `verify-full` con huella de CA coincidente. Sin acceso a otros proyectos.
- **Migración:** `0005 → 0006` con `REFERENCE_MIGRATION_ROLE=reference_owner`; no se aplicó
  `0007` (Time Zones). Objetos de `reference` con dueño `reference_owner`.
- **Dependencias:** Locales v2, Regions v1 y Countries v1 presentes con los digests aprobados;
  249 países, 8159 locales, integridad de Currency sin violaciones.
- **Snapshot e incorporación:** snapshot PREP v1 del commit `cc73158` con SHA-256/digest
  aprobados; `diff` real 8550 cambios; `incorporate` real `INCORPORADO snapshot_version=1`
  (2767 subdivisiones, 5534 nombres, 249 coberturas, 0 recodificaciones). Estado persistido
  verificado (156 `complete` / 93 `not_applicable`), `artifact` con digest coincidente,
  48 constraints y 20/20 triggers habilitados. Segunda incorporación `NO-OP` con huellas de
  las 6 tablas idénticas. Evidencia en `acceptance/subdivisions/gi-dev/evidence/`.
- **Permisos:** `reference_loader` con `SELECT`/`INSERT` en las 6 tablas de Subdivisions,
  `UPDATE` solo de columnas permitidas, sin `DELETE`/`TRUNCATE`/`CREATE`; `reference_reader`
  solo `SELECT` en las 33 tablas/vistas de catálogo y sin escrituras; `PUBLIC`/`anon`/
  `authenticated` sin privilegios de tabla.
- **Consultas representativas iniciales:** 10/10 PASS contra la API real sobre `gi-dev`,
  conectada como `reference_loader` antes de disponer de la credencial de `reference_reader`.
- **Cierre con `reference_reader`:** previa verificación de ausencia de conexiones activas y de
  consumidores conocidos, con autorización humana se configuró una contraseña única y robusta
  en `gi-dev` (guardada fuera del repositorio en `~/.gi/gi-dev/reference-reader.json`, ACL del
  usuario; sin secreto en evidencia). No cambiaron atributos/permisos ni otros roles.
  - API real conectada como `reference_reader`: **10/10 PASS** y `POST /v1/subdivisions` 405.
  - Intentos directos de `INSERT`, `UPDATE`, `DELETE`, `CREATE TABLE`, `UPDATE` de snapshot y
    `DELETE` de cobertura: **6/6 rechazados** con SQLSTATE `42501`; huellas de las 6 tablas
    idénticas antes/después.
  - Evidencia en `acceptance/subdivisions/gi-dev/evidence/` (`10`–`14`); detalle en
    `acceptance/subdivisions/gi-dev/README.md`.
- **Pendiente de integración:** revisar e integrar la rama de evidencias
  `feature/refe-11-gi-dev-evidence` en `develop`; no se tocó `0007`, otros entornos ni roles.

## Decisiones y arquitectura registradas

- Modelo: `subdivision_snapshot`, `subdivision`, `subdivision_locale`, `subdivision_alias`,
  `subdivision_coverage`, `subdivision_recoding`; sin `tenant_id`, sin jerarquía interna ni
  CRUD. `subdivision` incluye índice de búsqueda interno denormalizado (`names_text`,
  `aliases_text`, `sort_names`) mantenido por la incorporación (`refresh_search_index`); no
  es API pública y el `reference_loader` recibe `UPDATE` solo de columnas mutables.
- `subdivision` sin textos; nombres y alias normalizados (sin mayúsculas, acentos ni
  controles) para búsqueda; fallback de lectura pedido → `en` → `es` con
  `name_locale_id`/`name_locale_code`/`name_is_fallback`; desempate por nombre normalizado
  del locale efectivo → `iso_code` → `subdivision_id`; comodines `LIKE` escapados con
  `ESCAPE '!'`.
- Perfil de selección v1 empaquetado (`selection-profile.v1.json`): un override por país
  gobierna sus categorías incluidas y conserva las exclusiones globales; `alpha2` de
  overrides validado contra Countries. Categorías protegidas en base por forma y en dominio
  contra el perfil efectivo.
- **Cobertura:** `pending` = país sin filas publicadas en la versión; `complete` = país
  cubierto con al menos una subdivisión publicada (activa **o retirada**) y categorías del
  perfil; `not_applicable` = sin subdivisiones elegibles y sin filas; toda entrada con
  justificación. Un país con todas sus subdivisiones retiradas sigue `complete` en la versión
  vigente y en las históricas. `/coverage` acepta `snapshot_version` opcional para consultar
  la fila histórica inmutable de esa versión (omitiéndolo, la vigente); errores
  `invalid_snapshot_version` (422) y `snapshot_version_not_found` (404).
- Dependencias directas: `locales`, `countries`; `regions` solo transitiva por `countries`;
  sin ciclos ni imports cruzados. Grafo en `docs/dependency-graph.json` con
  `incorporationOrder` de siete módulos (seis en 009; Time Zones se sumó en 010).
- Lock exclusivo `gi-common-reference.subdivisions.incorporation` + compartidos sobre locales
  y countries; constraints diferidas y triggers protegen identidad (incluido `country_id`
  inmutable), códigos, vigencia, sucesores (existencia y no-ciclo en DB), recodificación,
  inmutabilidad y no borrado.
- El reader reutiliza conexiones sanas por instancia, usa statements preparados y
  `QueryContext` (versión de Subdivisions y catálogo Locale con su propia versión) en una
  consulta por request de listado; la búsqueda principal operar sobre el índice
  denormalizado y el lateral de nombre mostrado solo sobre la página.

## Revisión independiente (subagente `reviewer`, solo lectura)

1. **`0e971b2` → CHANGES_REQUESTED** (11 hallazgos). Resueltos en `26b4c02`: perfil por país
   no aditivo y `alpha2` validado; `complete`/cobertura ajustada luego en 49eb8c5; `total`
   con `offset > total`; sobre de error `/resolve` y 405; OpenAPI con required/format/bounds/
   default/503; trigger DB de ciclos de sucesores; `country_id` inmutable en dominio/trigger/
   GRANT; comodines `LIKE` escapados; p95 con `reference_reader`; docs y huecos de pruebas.
   Re-revisión `26b4c02` → **APPROVED**.
2. **`49eb8c5` (cobertura todas retiradas + consulta histórica + optimización) →
   CHANGES_REQUESTED**: desempate `sort_name` debía usar el locale efectivo (corregido en
   `900bd46`); prueba histórica debía distinguir estados entre versiones (agregada);
   documentación/estado. Re-revisión `900bd46` → **CHANGES_REQUESTED**: la prueba p95 se
   había debilitado a concurrencia 1 y `LocaleCatalog.snapshot_version` estaba
   sobrecargado. Resueltos en `e73b431`: concurrencia 4 con warmup concurrente e índice
   denormalizado real, `QueryContext` dedicado y protección de privilegios/runbook.
   Re-revisión `e73b431` → **APPROVED** (observación LOW no bloqueante: el fallback
   `_count_subdivisions` aún usa el filtro histórico sobre tablas normalizadas cuando
   `offset > total`; con la incorporación normal está sincronizado).
3. **`53cbce8` (guardas de pruebas cerradas, solo tests)**: fijada la prueba de downgrade
   0005 a la revisión `0005` y allowlist explícita `spec_009_test_updates` en 004/005 para
   los tests actualizados por el sexto catálogo; producto/contratos/migraciones de 001–004
   siguen verificados sin cambios. Re-revisión `53cbce8` → **APPROVED**.

No quedan hallazgos bloqueantes ni pendientes de revisión independiente del alcance 009.

## Pendientes y limitaciones declaradas

- **Aceptación visual/teclado en consumidor real:** PENDIENTE (no hay frontend reutilizable
  en este repo; se verificó un consumidor de prueba HTTP; no se construyó app ni se amplió
  Design System).
- **Etapa PREP / catálogo mundial real:** la incorporación del snapshot PREP v1 aprobado se
  verificó en REFE-11 (ver sección anterior) con la CLI real y PostgreSQL descartable; la
  fixture de 009 sigue siendo sintética y la medición p95 es local sobre 1.015 subdivisiones
  sintéticas con concurrencia 4, no un benchmark del catálogo mundial ni de producción ni de
  Supabase remoto.
- **CI Linux:** el repositorio no tiene workflow CI definido; no se agregaron Windows/macOS.
  La verificación fue local con Docker en Windows (venv auxiliar del worktree).
- **Producción / privacidad / facturación:** no tocados. **Supabase `gi-dev`:** la
  incorporación real de Subdivisions y la verificación de `reference_reader` están documentadas
  en la sección «Cierre en Supabase gi-dev»; no se tocaron otros proyectos ni entornos.
- **`acceptance/cross-module/evidence/`:** conserva la línea base histórica de 006; la
  corrida actualizada de 6 catálogos/head 0006 está registrada en este status y en
  `acceptance/subdivisions/`.
- **Observación LOW no bloqueante:** el conteo de fallback `_count_subdivisions` cuando
  `offset > total` usa el filtro sobre tablas normalizadas en lugar del índice
  denormalizado; conviene unificarlo en una iteración futura junto con la limpieza de
  constantes históricas. No afecta resultados con incorporación normal.
- **PR en borrador:** https://github.com/jlbellonGmail/gi-common-reference/pull/21 (base
  `develop`, rama `feature/009-administrative-subdivisions`); nunca mergeado por el agente.
- **Aprobación humana final:** pendiente (HITL de José Luis); no se presenta como aprobada.

## Siguiente paso

El PR #21 de la spec 009 y el PR #23 de REFE-11 fueron mergeados en `develop` (`ebdfd19` y
`9f0ddf8`), y la etapa PREP produjo el snapshot mundial v1 (PR #11 de PREP, `cc73158`), cuya
incorporación se verificó en local y en Supabase `gi-dev` (sección Cierre en Supabase gi-dev).
Queda revisar e integrar la rama de evidencias `feature/refe-11-gi-dev-evidence`; no se hizo
release, tag ni importación a producción u otro entorno remoto.
