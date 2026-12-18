# Status 010 - Time Zones (etapa Reference)

Estado vivo y verificable (AGENTS.md). La etapa implementada es E1-E2; E3/E4 quedan PENDING.

- Rama: `feature/010-time-zones` en `D:\proyectos\worktrees\gi-common-references\feature-010-time-zones`.
- Base verificada: `origin/develop` `27189dc` (001-008 mergeadas). No se tocó la rama/worktree de
  divisiones administrativas (`feature/009-administrative-subdivisions`).
- AI-NATIVE detectada: CLI/lock `v4.0.1` (`878322ae4f3d0fd0446330e83b86761aa9a32d5e`). No se
  actualizó el framework ni se invocaron comandos inexistentes (sin Native Acceptance ni Dependency
  Graph nativos en v4.0.1).
- Perfil de ejecución: OpenCode Go, DeepSeek V4.1 Flash 1214; esfuerzo predeterminado (el cliente no
  expuso selector de esfuerzo). Uso de tokens no medido por la herramienta; no se estima.
- Fuentes primarias consultadas para diseño (no se descargó tzdb): `https://www.iana.org/time-zones`,
  `https://data.iana.org/time-zones/theory.html`, `https://data.iana.org/time-zones/tzdb/zone1970.tab`.

## Gates

- `node .ai-native/ai-native.mjs sdd validate 010-time-zones`: PASS (nivel normal).
- `node .ai-native/ai-native.mjs hitl --base origin/develop`: PASS, riesgo high, `human_gate:
  required` (merge = decisión humana; no se hizo push/merge).
- Revisión independiente: programada con `sdd review begin` (ver sección final).

## Evidencia por task

### T1 - Especificación, roadmap y contrato PREP (done)
- `specs/010-time-zones/{brief,spec,plan,tasks,roadmap,entrega-prep,resumen-jose-luis}.md`.
- `docs/dependency-graph.json`: módulo `timezones`, migración `0006`, tablas propias, `dependsOn:
  ["locales","countries"]`, orden de incorporación al final (6 módulos).
- `sdd validate 010-time-zones`: PASS.

### T2 - Migración 0006 y privilegios (done)
- `migrations/versions/0006_time_zones.py`: 5 tablas, constraints de formato/estado, índices únicos
  case-insensitive, triggers de inmutabilidad y disjunción canónico/alias, FKs a Locale y Countries,
  `downgrade 0005`, grants condicionales; `docs/operacion.md` bloque `runbook:grants` actualizado.
- `pytest tests/integration/timezones/test_migration_0006.py`: 7 passed (dentro de 11 de integración).
- `pytest tests/integration/test_runbook.py tests/integration/units/test_runbook_units.py`: PASS
  (incluido en 172 passed abajo).

### T3 - Contrato de snapshot, digest, schema y ejemplo (done)
- `contracts/time-zones-snapshot.v1.{schema,example}.json` + copia empaquetada; reader JSON Schema;
  `tests/fixtures/timezones.py` sintético y no productivo; `content_digest` con paridad de vectores
  de Locale.
- `tests/unit/timezones/test_snapshot_contract.py` y
  `tests/contract/timezones/test_time_zones_snapshot_contract.py`: PASS.

### T4 - Dominio puro y diff (done)
- `timezones/domain/{model,catalog,snapshot,digest,errors,ports}.py`; `timezones/application/diff.py`.
- `tests/unit/timezones/test_catalog.py`: cubre unicidad, alias sin colisión/cadena, destino
  inmutable, renombre con alias, omisiones, país-zona (zona sin país, país multi-zona),
  localizaciones opcionales/locale inactive, metadatos tzdb/procedencia, dependencias y A/B/C/D.

### T5 - Incorporación, repositorio y CLI (done)
- `timezones/application/incorporate.py`, `timezones/infrastructure/postgres_repository.py`,
  `timezones/interfaces/cli.py`; locks compartidos Locale/Countries + exclusivo Time Zones;
  transacción atómica; `diff` de solo lectura.
- `tests/integration/timezones/test_incorporation.py`: PASS (alta, no-op, rechazos atómicos,
  ejemplo sellado por CLI, v2 con renombre/retiro, API compuesta con rol `reference_reader`).

### T6 - Consultas, búsqueda, resolución, metadatos y motor (done)
- `timezones/application/queries.py`, `timezones/infrastructure/postgres_reader.py`,
  `timezones/infrastructure/runtime.py` (`ZoneInfoRuntime`).
- Búsqueda tolerante a mayúsculas/acentos con `normalize_text`, tokens AND, sin duplicar alias por
  zona, orden binario `iana_name`/`timezone_id`, paginación `limit` 1..200/`offset`, fallback IANA
  con `label_fallback=true`.
- `tests/unit/timezones/test_queries.py`: PASS.
- `tests/unit/timezones/test_temporal_engine.py`: 5 casos con `zoneinfo` y tzdb `tzdata 2026.5`
  (`IANA_VERSION=2026e`): hora repetida, inexistente, offset fraccionario, cruce de fecha,
  recurrencia civil 23 h/25 h vs duración absoluta 24 h; valores esperados de reglas IANA
  documentadas en el archivo, no calculados por código del repo.

### T7 - API pública, OpenAPI y composición (done)
- `timezones/interfaces/http.py`: `/v1/time-zones` (búsqueda/paginación), `/{timezone_id}`,
  `/resolve/{identifier:path}`, `/by-country/{country_id}`, `/version` (metadatos + runtime),
  errores 404/422/503, sin escritura (405). OpenAPI publicado `contracts/time-zones-api.v1.openapi.json`
  = generado por `python -m gi_common_reference.app time-zones`.
- `app.py` dispatch `/v1/time-zones*` y `/v1/openapi/time-zones.json`; `bootstrap.py` adaptadores;
  `architecture.json` y `pyproject.toml` actualizados; `release/orchestrator.py` reconoce `diff` de
  Time Zones.
- Pruebas: `tests/contract/timezones/test_time_zones_api.py`,
  `tests/contract/test_{architecture,module,composition_root,layer_imports}_contract.py` /
  `test_composition_root.py`: PASS.

### T8 - Pruebas y aceptación local con evidencia (done)
- `tests/unit/timezones`: 40 passed.
- `tests/integration/timezones`: 11 passed.
- `tests/integration/timezones/test_dependency_direction.py`: Time Zones solo depende de Locale y
  Countries; ningún catálogo anterior ni trigger lo referencia.
- `python tools/acceptance/time_zones_acceptance.py --base origin/develop`: exit 0; evidencia en
  `acceptance/time-zones/evidence/`:
  - `01-environment.txt` sha256 `028403136557496fa7e5a4c51c098eafd7f598b006e722cebc836058fbaa5e69`
    (HEAD de código `991d836`; el commit siguiente solo agrega esta evidencia y el estado)
  - `02-inputs-sha256.json` sha256 `f0761c002b7d942e4509a8a856abbe9a28c42c65f66c147543111351c6969423`
  - `03-commands.json` sha256 `c839acaa2afad8204b0f83476058588762b12e817325788d9678e002bd58750c`
  - `04-http-transcripts.json` sha256 `e1daec58cfc16c69cb2a9846c2b781405002de30d983fc3eca09da056707f557`
  - `05-acceptance-results.txt` sha256 `4d83e73771d38a3caf9e79c7a4d24159da0ceef3fa17513b30a0ee2e135cc050`
  - `06-manifest-sha256.txt`
- Recorrido verificado en la aceptación: carga local de fixture por CLI → consulta por ID →
  búsqueda con país/locale → selección → resolución de alias `US/Eastern` → referencia desde una
  tabla consumidora de prueba con FK real → lector sin permiso de escritura → fallback/errores.

### T9 - Documentación y verificaciones globales (done)
- `docs/operacion.md` (migración 0006, grants, CLI `incorporate|diff`, API y metadatos),
  `docs/desarrollo.md` (schema, ejemplo y aceptación local), `README.md` (catálogo Time Zones).
- `pytest tests/unit tests/contract/timezones tests/integration/timezones tests/acceptance/test_time_zones_acceptance.py -q`:
  **2331 passed** (2026-12-17).
- `pytest tests/contract/test_architecture_contract.py ... test_installed_package.py
  tests/integration/test_runbook.py tests/integration/units/test_runbook_units.py
  tests/integration/test_migration_env.py -q`: **172 passed**.
- `pytest tests/integration/test_release_incorporation.py tests/integration/test_migration_role.py
  tests/integration/units/test_dependency_direction.py
  tests/integration/timezones/test_dependency_direction.py
  tests/acceptance/test_cross_module_acceptance.py -q`: **42 passed**. Los subprocesos de esas
  pruebas se ejecutaron apuntando temporalmente el `.pth` editable del entorno local a este worktree
  y se restauró a su valor anterior (`feature-009-...`); no se modificó ese worktree.
- `ruff format --check .` PASS (425 archivos); `ruff check .` PASS; `mypy` strict PASS (320 archivos).

## Revisión independiente

- El modelo del reviewer está configurado en `opencode.json` (`agent.reviewer.model =
  opencode-go/kimi-k2.7-code`), no disponible en la suscripción. Se relanzó el agente `reviewer`
  en contexto aislado y solo lectura con el modelo disponible `opencode-go/deepseek-v4.1-flash`
  (sin cambiar configuraciones globales ni el `opencode.json` versionado).
- **Ronda 1 (packet `675a8768277de748f17fdaa2`, commit `e8d9d05`) — CHANGES_REQUESTED:**
  1) faltaban corridas `sdd review validate` sobre la revisión; 2) OpenAPI de `GET /v1/time-zones`
     omitía el 404 `country_not_found`; 3) la migración 0006 no protegía en base el renombre con alias
     de respaldo; 4) evidencia de aceptación con HEAD del merge-base y ruta de venv no aislada;
     5) rollback sin 0006/0005; 6) `RULE_BY_CONSTRAINT` con nombre inexistente/incompleto;
     7) `runtime.tzdb_version` exponía la versión del paquete `tzdata` en lugar de la edición IANA.
- **Correcciones aplicadas ronda 1:** 404 declarado y regenerado el OpenAPI con test; constraint
  trigger diferido `timezone_rename_requires_alias` + función en downgrade y prueba SQL; evidencia
  regenerada desde el commit de código con worktree/HEAD/status y runner endurecido; rollback
  documentado para 0006/0005; mapa de constraints alineado y probado; `runtime.tzdb_version` usa
  `tzdata.IANA_VERSION` con fallback `null` y pruebas de contrato.
- **Ronda 2 (packet `5e83033cc726dba53de11149`, commit `3574b62`, con 6 corridas `sdd review
  validate` PASS) — CHANGES_REQUESTED (solo menores):** normalizar completamente rutas del venv en
  evidencia; `git status` limpio excluyendo evidencia generada; documentación de seis APIs/catálogos
  y logger de Time Zones.
- **Correcciones aplicadas ronda 2:** runner normaliza cualquier ruta bajo `.venv` a `<venv>/...` y
  registra `git status` excluyendo la evidencia generada; documentación actualizada; evidencia
  regenerada sobre el commit de código `991d836`.
- **Ronda 3 (packet `0c24217675c957da17fd88d8`, revisión `6c112b0`, 5 corridas `sdd review validate`
  PASS) — APPROVED:** revisor independiente en contexto aislado y solo lectura
  (`opencode-go/deepseek-v4.1-flash`) emitió `VERDICT: APPROVED` sin hallazgos abiertos; verificó
  migración/downgrade, privilegios, atomicidad, idempotencia, compatibilidad `zoneinfo` y
  conservación de identidad/alias, además de los tres puntos menores previos.
- **Registro en el ledger de AI-NATIVE:** `sdd review record --kind independent` fue rechazado
  porque el subagente de OpenCode no produce el `receipt` atestado por el hook del runtime
  (`no runtime receipt for this review`). No se registró autorrevisión como independiente; el
  veredicto independiente y el packet quedan como evidencia, y el gate humano de merge sigue
  `required`. El commit final tras la revisión solo actualiza este `status.md` (código idéntico a
  `6c112b0`).

## Etapas y pendientes

- **E1 Diseño y contratos:** PASS.
- **E2 Implementación Reference y aceptación local:** PASS (fixtures sintéticos; no catálogo mundial).
- **E3 PREP y paquete mundial versionado:** PENDING (fuera de alcance).
- **E4 Importación y aceptación integrada:** PENDING (fuera de alcance; sin consumidores reales).
- **Decisiones humanas:** revisar/aprobar el diff y el merge; aprobar perfil `tzdb-iana-v1` y la
  política de alias inmutable/renombre con alias; decidir si E3 incluye localizaciones `es` opcionales.
- **Próximo paso:** PREP implementa el contrato de `entrega-prep.md` y genera el paquete mundial
  versionado; luego se importa en entorno local/gi-dev para E4.
