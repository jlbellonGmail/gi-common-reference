# Tasks 010 - Time Zones (etapa Reference)

- [x] **T1. Especificación, roadmap y contrato de entrega a PREP.** Brief, spec, plan, roadmap E1-E4, grafo actualizado y `entrega-prep.md`. RF-9, RF-13
  - Done when: `spec.md`, `plan.md`, `brief.md`, `roadmap.md` y `entrega-prep.md` existen; el grafo declara `timezones` con dependencias `locales` y `countries`; `sdd validate 010-time-zones` PASS.

- [x] **T2. Migración 0007 y privilegios.** Tablas, constraints, triggers, FKs a Locale/Countries, grants mínimos, `downgrade 0006` y bloque `runbook:grants`. RF-1, RF-3, RF-4, RF-7, RF-8, RF-23
  - Done when: `pytest tests/integration/timezones/test_migration_0007.py tests/integration/test_runbook.py` PASS; `reference_reader` solo SELECT y `anon`/`authenticated`/`PUBLIC` sin acceso.

- [x] **T3. Contrato de snapshot, digest, schema y ejemplo sintético.** Schema empaquetado/publicado, ejemplo sellado, lector JSON Schema, fixture builder sintético. RF-9
  - Done when: `pytest tests/unit/timezones/test_snapshot_contract.py tests/contract/timezones/test_time_zones_snapshot_contract.py` PASS; schema publicado = empaquetado y ejemplo sellado no productivo.

- [x] **T4. Dominio puro y validación de catálogo.** Identidad, unicidad, alias sin cadenas, renombre con alias, completitud, asociaciones país-zona, localizaciones opcionales, metadatos tzdb/procedencia, A/B/C/D y plan de cambios. RF-2, RF-3, RF-4, RF-5, RF-6, RF-7, RF-8, RF-9, RF-10
  - Done when: `pytest tests/unit/timezones/test_catalog.py` PASS con un caso por regla de rechazo.

- [x] **T5. Incorporación transaccional, repositorio Postgres y CLI `incorporate|diff`.** Locks, rollback atómico, idempotencia, relaciones y salida sin credenciales. RF-10, RF-11
  - Done when: `pytest tests/integration/timezones/test_incorporation.py` PASS (alta, no-op, rechazos atómicos, v2 con renombre/retiro y diff sin escritura).

- [x] **T6. Consultas, búsqueda, resolución, metadatos y lector Postgres.** Filtro por país, locale, fallback IANA, tolerancia mayúsculas/acentos, paginación determinista, alias sin duplicados y compatibilidad con runtime `zoneinfo`. RF-12, RF-14, RF-15, RF-16, RF-17, RF-18, RF-19, RF-22
  - Done when: `pytest tests/unit/timezones/test_queries.py tests/unit/timezones/test_temporal_engine.py` y lector Postgres en integración/contrato PASS.

- [x] **T7. API pública, OpenAPI y composición.** `/v1/time-zones*`, dispatch en la app, OpenAPI publicado = generado, solo lectura (405) y errores 404/422/503. RF-13, RF-20, RF-21
  - Done when: `pytest tests/contract/timezones/test_time_zones_api.py` y `tests/integration/timezones/test_incorporation.py` PASS; `ruff`, `mypy` y contratos de arquitectura/composición PASS.

- [x] **T8. Pruebas y aceptación local con evidencia.** Unitarias de dominio/consultas/motor temporal, integración de migración/incorporación/lector, contrato, aceptación caja negra local y runner de evidencia. RF-13, RF-22
  - Done when: `python tools/acceptance/time_zones_acceptance.py` exit 0 y deja `acceptance/time-zones/evidence/*`; recorrido carga→consulta→búsqueda→selección→alias→consumidor verificado.

- [x] **T9. Documentación y verificación global.** `docs/operacion.md`, `docs/desarrollo.md`, `README.md`, resumen para José Luis, checks `ruff`/`mypy`/pytest/sdd/hitl y revisión independiente acotada al diff. RF-23
  - Done when: `ruff format --check .`, `ruff check .`, `mypy`, suites afectadas, `sdd validate 010-time-zones`, `hitl --base develop` y revisión independiente registradas en `status.md`.

- [x] **T10. Release transitorio y correcciones de la revisión independiente.** `timezones` opcional en el release, sobre de error en 404/405, guardas con `subdivisions`, `diff` de metadatos publicados y `.serena/` ignorado. RF-11, RF-20, RF-24
  - Done when: `pytest tests/unit/release tests/integration/test_release_incorporation.py tests/unit/timezones tests/contract tests/integration/timezones` PASS; `ruff`, `mypy` y `git diff --check origin/develop` PASS.

- [x] **T11. Excepciones de alias del perfil (propuesta).** Spec D-1 y CA-14, `entrega-prep.md`, nota de operación y pruebas; sin cambios de código, schema ni migración. RF-5, RF-9
  - Done when: `pytest tests/unit/timezones tests/contract/timezones` PASS; `sdd validate 010-time-zones` PASS; la lista queda marcada como pendiente de aprobación final.

## Roadmap de la etapa

- **E1 Diseño y contratos — PASS** (spec, plan, grafo, esquema, OpenAPI, contrato PREP).
- **E2 Implementación Reference y aceptación local — PASS** (migración 0007, módulo, pruebas, aceptación local con fixtures sintéticos).
- **E3 PREP y paquete mundial versionado — PENDING** (fuera de alcance: no se modificó PREP ni se descargó tzdb; contrato y perfil `tzdb-iana-v1` documentados en `entrega-prep.md`).
- **E4 Importación y aceptación integrada — PENDING** (no hay catálogo mundial ni módulos Agendas/Pagos/Vigencia reales).
