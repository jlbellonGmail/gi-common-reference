# Status 009 — Administrative Subdivisions (REFE-08)

Estado vivo y verificable. El estado real sale de este archivo, `tasks.md`, git y los
comandos citados. **No hay aceptación mundial ni de producción** en esta etapa: es la etapa
REFERENCE con fixtures sintéticos.

- **Rama / worktree:** `feature/009-administrative-subdivisions` en
  `D:\proyectos\worktrees\gi-common-references\feature-009-administrative-subdivisions`
  (creada desde `develop` `66a0bef`).
- **Perfil:** José Luis, responsable técnico y aprobador humano. Modo: ejecución autónoma
  acotada. Modelo de sesión observable: DeepSeek V4.1 Flash 1214 (predeterminado del
  entorno); esfuerzo no configurado explícitamente → predeterminado.
- **Commits:** `0e971b2` implementación inicial; commit siguiente corrige hallazgos de la
  revisión independiente (ver «Revisión independiente»).
- **Alcance:** catálogo global `subdivisions`, perfil de selección v1, cobertura, alias,
  contratos read-only `/v1/subdivisions*`, snapshot PREP v1, migración 0006, grafo y
  aceptación con fixtures sintéticos.

## Gates e hitos

- H1 brief/spec/plan/tasks/perfil/grafo: **PASS** (`sdd validate 009-administrative-subdivisions` PASS, nivel normal).
- H2 migración 0006 y fronteras: **PASS** (`tests/integration/subdivisions`: 4 passed; arquitectura/fronteras/composición: 122 passed).
- H3 dominio/snapshot/digest: **PASS** (`tests/unit/subdivisions`: 15 passed; snapshot contract: 5 passed).
- H4 incorporación/lector/CLI: **PASS** (integración: 4 passed; aceptación CLI/atómica/consumidor: 3 passed).
- H5 API/composición/contratos: **PASS** (`tests/contract/test_subdivisions_api.py`: 12 passed; snapshot 5; total contrato 17).
- H6 aceptación con fixtures + transversal: **PASS** (aceptación subdivisions 3 passed; transversal 006+009: **29 passed**).
- H7 documentación/revisión independiente/cierre: **PASS en lo ejecutado**; gate humano final y merge **PENDING / HITL de José Luis**.
- `hitl --base develop`: **PASS** estructural, riesgo **high**, `human_gate: required` — la aprobación humana final y el merge NO son del agente.
- Revisión independiente: **CHANGES_REQUESTED en `0e971b2` → hallazgos resueltos y re-revisión de lo afectado registrada abajo** (subagente `reviewer` separado, solo lectura, modelo de la sesión DeepSeek V4.1 Flash 1214; el primer intento con el modelo configurado `kimi-k2.7-code` falló por modelo no disponible y no se cambió a otro proveedor).

## Evidencia técnica ejecutada (2026-12-17, local Windows + Docker Postgres 16)

- `pytest tests/unit/subdivisions tests/contract/test_subdivision_snapshot_contract.py tests/contract/test_subdivisions_api.py tests/integration/subdivisions tests/acceptance/test_subdivisions_acceptance.py -q -s` → **39 passed** (15 unit + 5 snapshot + 12 API + 4 integración + 3 aceptación).
- `pytest tests/acceptance/test_cross_module_acceptance.py -q -p no:cacheprovider` → **29 passed** (re-ejecutado tras corregir los hallazgos; base con 6 catálogos, migración 0006 y API real).
- `pytest tests/integration/test_runbook.py tests/integration/test_migration_role.py tests/contract/test_architecture_contract.py tests/contract/test_module_contract.py tests/contract/test_composition_root.py tests/contract/test_layer_imports.py -q` → **130 passed**.
- `pytest tests/integration/test_release_incorporation.py -q` → **5 passed**; `tests/unit/release` → **78 passed** (expectativas actualizadas a 6 catálogos y `diff` en Subdivisions).
- `pytest tests/integration/test_runbook.py tests/integration/units/test_dependency_direction.py tests/integration/test_migration_role.py tests/contract/test_installed_package.py -q` → **28 passed** (pasada previa a la última corrección; runbook/migración re-ejecutados en el bloque de 130 passed).
- `ruff format --check .` / `ruff check .`: **PASS**.
- `mypy` (strict): **PASS** (`Success: no issues found in 314 source files`).
- `node .ai-native/ai-native.mjs sdd validate 009-administrative-subdivisions`: **PASS**.
- p95 búsqueda (fixture sintética, 1.015 subdivisiones, 8 hilos, 200 solicitudes, Postgres 16 local, lector `reference_reader`): **p95 93,16 ms / mediana 30,41 ms / max 201,64 ms**; ejecuciones previas p95 124,04 / 125,60 / 148,67 ms. Detalle y límites en `acceptance/subdivisions/README.md`.
- **No ejecutado:** suite completa `pytest -q` de todo el repositorio (los módulos tocados y aceptaciones transversales sí se ejecutaron; se declara explícitamente). No hay workflow CI Linux en el repositorio.

## Decisiones y arquitectura registradas

- Modelo: `subdivision_snapshot`, `subdivision`, `subdivision_locale`, `subdivision_alias`, `subdivision_coverage`, `subdivision_recoding`; sin `tenant_id`, sin jerarquía interna ni CRUD.
- `subdivision` sin textos; nombres y alias normalizados para búsqueda SQL sin acentos; fallback de lectura pedido → `en` → `es` con `name_locale_id`/`name_locale_code`/`name_is_fallback`.
- Perfil de selección v1 empaquetado (`selection-profile.v1.json`): un override por país gobierna sus categorías incluidas (ya no se suma al default) y conserva las exclusiones globales; `alpha2` de overrides validado contra Countries. Categorías protegidas en base por forma (no vacía/sin bordes) y en dominio contra el perfil efectivo. Cobertura obligatoria por país de Countries: `complete` (al menos una subdivisión active), `pending` (sin subdivisiones), `not_applicable` (sin subdivisiones) con justificación.
- Dependencias directas: `locales`, `countries`; `regions` solo transitiva por `countries`; sin ciclos ni imports cruzados. Grafo en `docs/dependency-graph.json` con `incorporationOrder` de seis módulos.
- Lock exclusivo de incorporación `gi-common-reference.subdivisions.incorporation` + compartidos sobre locales y countries; constraints diferidas y triggers protegen identidad (incluido `country_id` inmutable), códigos, vigencia, sucesores (existencia y no-ciclo en DB), recodificación, inmutabilidad y no borrado.
- `country_id` de una subdivisión publicada es inmutable: un cambio territorial exige nueva identidad o sucesores; se rechaza en dominio y en DB y no se otorga `UPDATE(country_id)` al loader.
- Búsqueda SQL escapa comodines `LIKE` (`ESCAPE '!'`), `total` de paginación se calcula aunque `offset` exceda el total; errores de validación/405 usan el sobre estable `{snapshot_version, error}`; OpenAPI documenta 503, parámetros required/format/bounds/defaults.
- El lector Postgres reutiliza conexiones sanas por instancia para sostener p95 bajo concurrencia (cada sesión mantiene `REPEATABLE READ READ ONLY`).

## Revisión independiente (subagente `reviewer`, solo lectura)

**Revisión `0e971b2` — VERDICT: CHANGES_REQUESTED.** Hallazgos y resolución:

| # | Sev. | Hallazgo | Resolución |
|---|---|---|---|
| 1 | MEDIUM | Override de perfil aditivo/redundante; `alpha2` sin validar; CHECK de categorías fijo | `for_country` usa `included` del override (sin unión); perfil valida `alpha2` contra Countries; CHECK de categoría por forma y dominio por perfil; pruebas US+province / AR+state / alpha2 inválido |
| 2 | MEDIUM | `complete` aceptaba país solo con subdivisiones inactivas | Exige al menos una `active`; prueba unitaria de rechazo |
| 3 | MEDIUM | `pagination.total=0` si `offset > total` | Conteo independiente cuando la página queda vacía; prueba `offset=100` → total 14 |
| 4 | MEDIUM | `/resolve` sin `code` y 405 fuera del sobre estable | `code` opcional validado en servicio (`invalid_code` 422 con `snapshot_version`); handlers `RequestValidationError` y `StarletteHTTPException` con sobre estable; pruebas |
| 5 | MEDIUM | OpenAPI no reflejaba required/format/bounds/defaults ni 503 | OpenAPI parcheado y regenerado; asserts en contrato para coverage/country_id/limit/offset/code/503 |
| 6 | MEDIUM | Sin trigger DB de ciclos de sucesores | `check_subdivision_successor_cycles` + constraint trigger diferido + prueba SQL directa de ciclo A↔B |
| 7 | MEDIUM | Cambio de `country_id` publicado no restringido (marcado decisión humana) | Resuelto con evidencia de la spec («cambio territorial exige sucesores o nueva identidad»): inmutable en dominio, trigger y GRANT; prueba unitaria e integración SQL |
| 8 | LOW | Comodines LIKE sin escapar | `ESCAPE '!'` con `_like_escape`; pruebas `%` y `_` |
| 9 | LOW/MED | README p95 decía `reference_reader` pero usaba admin; evidencia 006/status desactualizados | Prueba p95 ahora usa `reference_reader`; README actualizado; nota histórica en `acceptance/cross-module/README.md`; este status actualizado |
| 10 | LOW | Docs con «cinco catálogos»/diff sin Subdivisions | Actualizados `README.md`, `docs/operacion.md`, `docs/desarrollo.md`, docstrings de `app.py`/`bootstrap.py`/pruebas de aceptación |
| 11 | LOW | Huecos de pruebas (B/C admisión, recodificación integrada, reasignación, etc.) | Agregadas pruebas B/C, recodificación integrada con lector y código histórico no resoluble, reasignación en dominio, ciclo/country_id SQL, `complete` sin activas, perfil por país, offset, `/resolve` sin code, comodines |

**Re-revisión del delta (solo archivos afectados por los hallazgos) sobre `26b4c02` — VERDICT: APPROVED.** El revisor verificó los 11 hallazgos como resueltos y no detectó regresiones. Observaciones residuales no bloqueantes registradas para la etapa siguiente (no cambian el veredicto): (a) `StarletteHTTPException` devuelve `snapshot_version: null` y no reenvía la cabecera `Allow` en 405 con catálogo no vacío; (b) definir en la siguiente revisión/PREP el estado de cobertura de un país cuyas subdivisiones estén todas retiradas (hoy `complete` exige al menos una activa y `pending`/`not_applicable` no admiten filas cargadas).

## Pendientes y limitaciones declaradas

- **Aceptación visual/teclado en consumidor real:** PENDIENTE (no hay frontend reutilizable en este repo; se verificó un consumidor de prueba HTTP; no se construyó app ni se amplió Design System).
- **Etapa PREP / catálogo mundial real:** fuera de alcance; la fixture es sintética y no prueba cobertura mundial.
- **CI Linux:** el repositorio no tiene workflow CI definido; no se agregaron Windows/macOS. La verificación fue local.
- **Supabase remoto / producción / privacidad / facturación:** no tocados.
- **`acceptance/cross-module/evidence/`:** conserva la línea base histórica de 006 (5 catálogos/head 0005); la corrida actualizada de 6 catálogos/head 0006 está en la evidencia de este status y en `acceptance/subdivisions/`.
- **PR en borrador:** https://github.com/jlbellonGmail/gi-common-reference/pull/21 (base `develop`, rama `feature/009-administrative-subdivisions`); nunca merge.
- **Aprobación humana final:** pendiente (HITL de José Luis); no se presenta como aprobada.

## Siguiente paso

Entregar la rama y el PR en borrador a José Luis para aprobación humana y merge. Después
del merge, iniciar la etapa PREP (obtención del catálogo mundial ISO 3166-2, perfil por país
y snapshot real aprobado), sin reutilizar estas fixtures como datos productivos.
