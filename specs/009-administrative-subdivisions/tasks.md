# Tasks 009 — Administrative Subdivisions

- [x] **T1. Artefactos SDD, perfil y grafo.** Brief/spec/plan/tasks, perfil de selección v1, `docs/dependency-graph.json` (subdivisions depende de locales y countries; regions transitiva) y `architecture.json`.
  - Done when: `docs/dependency-graph.json` declara `subdivisions` con `dependsOn` `["locales", "countries"]`, `architecture.json` lo incluye en las cuatro capas y el perfil v1 está empaquetado con categorías incluidas/excluidas por país; `sdd validate` no reporta errores de spec/plan/tasks.

- [x] **T2. Migración 0006.** Tablas, constraints, exclusión temporal, triggers, privilegios y downgrade; pruebas SQL directas de invariantes.
  - Done when: `migrations/versions/0006_subdivisions.py` crea las seis tablas, constraints de formato/categoría/vigencia/sucesores, exclusiones diferidas y triggers de inmutabilidad/coherencia; `tests/integration/subdivisions` verifica rechazo de filas inválidas, `DELETE` prohibido y privilegios mínimos; `upgrade`/`downgrade base` pasan.

- [x] **T3. Dominio, snapshot, perfil y digest.** Modelo, códigos, normalización, admisión, validación pura y plan; schema/ejemplo publicados y empaquetados; lector.
  - Done when: `tests/unit/subdivisions` y `tests/contract/test_subdivision_snapshot_contract.py` pasan; schema publicado y empaquetado son equivalentes; el ejemplo sellado valida y reproduce el builder.

- [x] **T4. Infraestructura e incorporación.** Repositorio Postgres con locks, lector con búsqueda/fallback SQL, CLI `incorporate`/`diff`; pruebas de incorporación.
  - Done when: incorporar v1 es atómico e idempotente, v2 conserva identidades, un inválido se rechaza sin cambios y el lector sirve búsqueda, fallback y cobertura; `tests/integration/subdivisions` y `tests/acceptance/test_subdivisions_acceptance.py` pasan.

- [x] **T5. API y composición.** Endpoints, OpenAPI, despacho `app.py`, bootstrap, contratos publicados; pruebas de contrato/API.
  - Done when: `tests/contract/test_subdivisions_api.py` pasa con `reference_reader` sobre Postgres real; `/v1/subdivisions*` solo admite GET; OpenAPI generado = publicado = servido; los contratos y APIs existentes no cambian.

- [x] **T6. Aceptación con fixtures y transversal.** Snapshot de prueba v1/v2, inválido atómico, reenvío no-op, p95 documentado, consumidor de prueba, actualización de aceptación transversal 006 y regresiones.
  - Done when: la aceptación con fixtures pasa, la medición p95 ≤ 200 ms queda registrada con dataset/volumen/concurrencia/entorno/límites, el grafo se verifica en la aceptación transversal con 0006 y las suites relacionadas no tienen regresiones.

- [x] **T7. Documentación, revisión independiente y cierre.** README, operación/desarrollo, status real, revisión independiente, hallazgos resueltos, PR borrador si autorizado.
  - Done when: `README.md`, `docs/operacion.md` y `docs/desarrollo.md` documentan el catálogo; `status.md` registra evidencia real y pendientes; el revisor independiente emite veredicto y sus hallazgos quedan resueltos; gates y HITL final declarados sin merge.
