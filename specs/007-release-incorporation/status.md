# Status 007 — Incorporar un release completo de PREP

Estado vivo y verificable (AGENTS.md). El estado sale de este archivo, `tasks.md`, git y los comandos citados.

- Rama: `feature/007-release-incorporation` · base `develop` `cd0a82a` (001–006 mergeadas) · AI-NATIVE CLI v4.0.1 / lock v4.0.1
- Merge: decisión humana (PR a `develop`).

## Gates
- `node .ai-native/ai-native.mjs sdd validate 007-release-incorporation`: PASS (nivel normal). `hitl --base develop`: PASS, riesgo high, `human_gate: required` (merge = decisión humana).
- Entorno: `.venv` nuevo con `pip install -c constraints.txt -e ".[dev]"` (Python 3.13 del sistema, Docker local para testcontainers).

## Evidencia por task

### T1 — índice y grafo (done)
- `release/manifest.py`: rutas `catalogs/…` resueltas dentro de la carpeta dada (sin `..`, absolutas, `\` ni unidades), formato `sha256:<64 hex>`, catálogos del índice = grafo, versiones ascendentes y sin repetir; todos los problemas se listan juntos.
- `release/graph.py`: `incorporationOrder` validado contra `dependsOn` (dependencia tardía, ciclo, autodependencia, módulo desconocido, orden incompleto o repetido); solo módulos `gi_common_reference.<catálogo>.interfaces.cli`.
- `pytest tests/unit/release/test_manifest.py tests/unit/release/test_graph.py` → PASS (42 casos).
- Mutación: desactivar la comprobación `order.index(dependency) >= position` → 3 pruebas de `test_graph.py` FAIL; restaurada → PASS.

### T2 — orquestador y CLI (done)
- Cada snapshot se incorpora ejecutando la CLI del catálogo (módulo del grafo) como subproceso; sin imports de internos (`test_composition_root`, `test_layer_imports`, `architecture.json` sin cambios).
- `pytest tests/unit/release` → 77 passed (orden, parada, códigos, salida no reconocida = error, `diff` sin parada y `provisional`, integridad, resumen, nota de banderas, secretos, sin variable → 2 sin invocar, capacidades `diff`/`check-integrity` = parsers reales de las cinco CLIs).
- Mutación: no detenerse tras un rechazo → `test_the_first_rejection_stops_the_release_with_exit_1` FAIL; restaurada → PASS.

### T3 — integración Postgres real (done)
- `pytest tests/integration/test_release_incorporation.py` → 5 passed en 130 s (Postgres 16, testcontainers): CA-1 orden y cinco `INCORPORADO` + `INTEGRO`; CA-2 re-ejecución cinco `NO-OP` con snapshots idénticos; CA-3 Countries con Region inexistente → exit 1, Locales/Regions incorporados, Currencies/Units `NO EJECUTADO` y sin filas, reanudación → `NO-OP`, `NO-OP`, 3 `INCORPORADO`; CA-4 sha256 alterado → exit 2 sin ninguna fila; CA-5 `diff` sin escrituras (`SIN DIFF` ×2, 3 provisionales) y `NO-OP` tras incorporar; CA-7 banderas faltantes → `RF-49` + nota; CA-8 ninguna salida contiene la URL ni la contraseña.

### T4 — documentación y verificación (done)
- `docs/operacion.md` §13 «Incorporar un release completo» (PowerShell y bash, códigos de salida, sin transacción conjunta, idempotencia, `diff`/`provisional`, banderas, `content_digest`, `--graph`); `README.md` la referencia.
- D11: `test_14` de 006 compara el merge-base con la punta de 006 (`origin/feature/006-cross-module-acceptance`, ancestro estricto de HEAD) en vez de HEAD; sin esto CA-14 fallaría ante cualquier feature posterior que agregue código. Comprobado sobre `4299da2`: `CROSS_ACCEPTANCE_TIP=HEAD` (comportamiento anterior) → `test_14` FAIL (el diff incluye `src/gi_common_reference/release/`); por defecto (punta de 006) → PASS. `pytest test_02 test_14` + contratos de arquitectura/composición/capas/módulo → 120 passed.
- `ruff format --check .`, `ruff check .`, `mypy` (strict, 281 archivos): PASS.
- Ensayo con el release real de PREP v1.0.0 (`gi-common-reference-prep` `main` `8716e00`, sin modificarlo) sobre `postgres:16-alpine` descartable en `127.0.0.1`, roles del runbook, `alembic upgrade head`, rol `reference_loader`:
  1. `diff` en base vacía → exit 0; `SIN DIFF` en Locales/Regions; Countries, Currencies y Units `RECHAZADO (provisional)` (sin snapshot de Locale/Regions).
  2. `incorporate` con el paquete sin SVG → exit 1; Locales v2 `INCORPORADO` (8159), Regions v1 `INCORPORADO` (5 + 17); Countries `RECHAZADO` con 249 × `RF-49 … el asset no existe` y la nota de package-data; resto `NO EJECUTADO`.
  3. Banderas copiadas **temporalmente** al paquete (editable) → `incorporate` → exit 0: Locales/Regions `NO-OP`, Countries 249, Currencies 176 (262 asociaciones), Units 50 unidades / 14 magnitudes, `INTEGRO`.
  4. Re-ejecución → cinco `NO-OP`, `INTEGRO`, exit 0; `diff` → `SIN DIFF` ×2 y `NO-OP` ×3, exit 0.
  5. Ninguna salida contenía la contraseña del rol. SVG temporales retirados y contenedor detenido; el árbol no incluye banderas.

## Pendientes declarados
- Suite completa (`pytest` sin filtro, ~47 min en 006): NOT_EXECUTED en esta revisión; se ejecutaron `tests/unit`, `tests/contract`, `test_runbook.py`, la integración de 007 y `test_02`/`test_14` de 006 (ver «Regresión»).
- Revisión independiente (`sdd review`): no ejecutada en esta sesión.
- Copia de snapshots y banderas al repositorio: tarea del mantenedor, fuera de alcance (spec, «Casos límite»).

## Regresión
- `pytest tests/unit tests/contract tests/integration/test_release_incorporation.py tests/integration/test_runbook.py` (`PYTHONUTF8=1`, revisión `53c6886` + docs) → **2798 passed**, 0 failed, 722 s.
