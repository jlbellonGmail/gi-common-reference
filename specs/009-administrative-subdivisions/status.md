# Status 009 — Administrative Subdivisions (REFE-08)

Estado vivo y verificable. El estado real sale de este archivo, `tasks.md`, git y los
comandos citados. **No hay aceptación mundial ni de producción** en esta etapa: es la etapa
REFERENCE con fixtures sintéticos.

- **Rama / worktree:** `feature/009-administrative-subdivisions` en
  `D:\proyectos\worktrees\gi-common-references\feature-009-administrative-subdivisions`
  (creada desde `develop` `66a0bef`).
- **Perfil:** José Luis, responsable técnico y aprobador humano. Modo: ejecución autónoma
  acotada. Modelo de sesión observable: DeepSeek V4.1 Flash 1214 (predeterminado del
  entorno); esfuerzo no configurado explícitamente en el repositorio → predeterminado.
- **Alcance:** catálogo global `subdivisions`, perfil de selección v1, cobertura, alias,
  contratos read-only `/v1/subdivisions*`, snapshot PREP v1, migración 0006, grafo y
  aceptación con fixtures.

## Gates e hitos

- H1 brief/spec/plan/tasks/perfil/grafo: **PASS** (`sdd validate 009-administrative-subdivisions` PASS, nivel normal).
- H2 migración 0006 y fronteras: **PASS** (`tests/integration/subdivisions`; arquitectura/fronteras 122 passed).
- H3 dominio/snapshot/digest: **PASS** (`tests/unit/subdivisions`: 12 passed; snapshot contract: 5 passed).
- H4 incorporación/lector/CLI: **PASS** (integración 7 passed; aceptación CLI/atómica 3 passed).
- H5 API/composición/contratos: **PASS** (`tests/contract/test_subdivisions_api.py`: 12 passed).
- H6 aceptación con fixtures + transversal: **PASS en lo ejecutado** (ver evidencia abajo; aceptación transversal de seis catálogos re-ejecutada al cierre).
- H7 documentación/revisión independiente/cierre: **EN CURSO** hasta registrar revisión y PR.
- `hitl --base develop`: **PASS** estructural, riesgo **high**, `human_gate: required` — la aprobación humana final y el merge NO son del agente.
- Revisión independiente: **PENDIENTE / a registrar** (se usará subagente revisor separado, solo lectura; si no estuviera disponible se declararía `REVIEW_PENDING`).

## Evidencia técnica ejecutada (fechas 2026-12-17, local Windows + Docker Postgres 16)

- `pytest tests/unit/subdivisions -q` → **12 passed**.
- `pytest tests/contract/test_subdivision_snapshot_contract.py tests/contract/test_subdivisions_api.py -q` → **17 passed** (11 API + 6 snapshot; incluye OpenAPI publicado = generado = servido, catálogo vacío y `reference_reader`).
- `pytest tests/integration/subdivisions -q` → **7 passed** (incorporación v1/v2 idempotente y atómica, constraints/triggers y privilegios).
- `pytest tests/acceptance/test_subdivisions_acceptance.py -q -s` → **3 passed** (CLI `incorporate`/`diff` por subproceso, rechazo atómico, consumidor de prueba, p95 búsqueda).
- `pytest tests/acceptance/test_cross_module_acceptance.py -q -p no:cacheprovider` → **29 passed / 1 failed** en primera pasada; el único fallo fue una limitación del helper de prueba (`clone_with` reutilizaba la PK de `subdivision`) ya corregido en `FOREIGN_KEYS`; `test_08` re-ejecutado → **1 passed**. Re-ejecución completa pendiente de registrar abajo.
- `pytest tests/integration/test_runbook.py tests/integration/units/test_dependency_direction.py tests/integration/test_migration_role.py tests/contract/test_installed_package.py -q` → **28 passed**.
- `pytest tests/unit/release -q` → **78 passed** tras actualizar expectativas de 6 catálogos; `tests/integration/test_release_incorporation.py` actualizado (fallos de expectativas de 5→6 corregidos; re-ejecución pendiente).
- `pytest tests/contract -k "architecture or module or composition or layer" -q` → **122 passed**.
- `ruff format --check .` / `ruff check .`: **PASS**.
- `mypy` (strict): **PASS** (`Success: no issues found in 314 source files`).
- `node .ai-native/ai-native.mjs sdd validate 009-administrative-subdivisions`: **PASS**.
- p95 búsqueda (fixture sintética, 1.015 subdivisiones, 8 hilos, 200 solicitudes, Postgres 16 local): **p95 148,67 ms / mediana 51,16 ms / max 201,39 ms**; ejecución previa p95 125,60 ms. Detalle y límites en `acceptance/subdivisions/README.md`.

## Decisiones y arquitectura registradas

- Modelo: `subdivision_snapshot`, `subdivision`, `subdivision_locale`, `subdivision_alias`, `subdivision_coverage`, `subdivision_recoding`; sin `tenant_id`, sin jerarquía interna ni CRUD.
- `subdivision` sin textos; nombres y alias normalizados para búsqueda SQL sin acentos; fallback de lectura pedido → `en` → `es` con `name_locale_id`/`name_locale_code`/`name_is_fallback`.
- Slots de perfil de selección v1 empaquetados (`selection-profile.v1.json`): incluye provincias/estados/cantones/regiones administrativas/territorios/distritos federales/autónomos/prefecturas; excluye departamentos/municipios/localidades/comunas/distritos/parroquias/counties/boroughs. Cobertura obligatoria por cada país de Countries: `pending`, `complete`, `not_applicable` con justificación.
- Dependencias directas: `locales`, `countries`; `regions` solo transitiva por `countries`; sin ciclos ni imports cruzados. Grafo en `docs/dependency-graph.json` con `incorporationOrder` de seis módulos.
- Lock exclusivo de incorporación `gi-common-reference.subdivisions.incorporation` + compartidos sobre locales y countries; constraints diferidas y triggers protegen identidad, códigos, vigencia, sucesores, recodificación, inmutabilidad y no borrado.
- El lector Postgres reutiliza conexiones sanas por instancia para sostener p95 bajo concurrencia (cada sesión mantiene `REPEATABLE READ READ ONLY`).

## Pendientes y limitaciones declaradas

- **Aceptación visual/teclado en consumidor real:** PENDIENTE (no hay frontend reutilizable en este repo; se verificó un consumidor de prueba HTTP; no se construyó app ni se amplió Design System).
- **Etapa PREP / catálogo mundial real:** fuera de alcance; la fixture es sintética y no prueba cobertura mundial.
- **CI Linux:** el repositorio no tiene workflow CI definido; no se agregó Windows/macOS. La verificación fue local.
- **Supabase remoto / producción / privacidad / facturación:** no tocados.
- **PR en borrador:** a crear si las herramientas y autorización efectiva lo permiten; nunca merge.
- **Revisión independiente y resolución de hallazgos:** a completar antes del cierre final.

## Siguiente paso

Registrar revisión independiente (spec, diff, evidencias), resolver hallazgos, re-ejecutar
solo lo afectado, actualizar este `status.md`, crear PR en borrador y entregar a José Luis
para aprobación humana del gate final. Después de aprobación/merge, continuar con la etapa
PREP (obtención del catálogo mundial, perfil por país y snapshot real).
