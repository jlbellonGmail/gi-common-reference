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
  - `01-environment.txt` sha256
    `27fb864e3a8f2f88949c817e3ac6a938f9b8a9a31c8e14e6fe72d02e891c7952`
    (HEAD de código `552e6b6`; el commit siguiente solo agrega la evidencia y el estado)
  - `02-inputs-sha256.json` sha256
    `f0761c002b7d942e4509a8a856abbe9a28c42c65f66c147543111351c6969423`
  - `03-commands.json` sha256
    `c3b00881dbb7db6f6fdb16ed0ed86af9d0072f10f2691db6ecde04eae4bcdee6`
  - `04-http-transcripts.json` sha256
    `e1daec58cfc16c69cb2a9846c2b781405002de30d983fc3eca09da056707f557`
  - `05-acceptance-results.txt` sha256
    `6fb16df08f95b414a7706121b52c2483ff14e156dce69413ca20f3879dfd4a71`
  - `06-manifest-sha256.txt` sha256
    `c7566b11614201378be52891a0904ceb61b21c096521707df38b7f4723443a82`
  - Las sumas son sobre los bytes con LF, tal como los escribe el runner y los guarda git;
    `.gitattributes` marca la evidencia como `-text` para que el checkout no los convierta.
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

## Hallazgo de validación: suite completa (corregido)

- **Hallazgo:** la suite completa no se había corrido en las rondas anteriores (T9 solo registra
  subconjuntos). La validación posterior de `da1bcc8` con `pytest -q` dio **3 failed, 3691 passed**
  (2h15), y `git diff --check origin/develop` fallaba por un espacio final en
  `01-environment.txt:6`.
- **Fallos:** `test_downgrade_to_0004_removes_only_the_units_objects` (el downgrade a 0004 también
  quita 0006) y las guardas `test_14` de Currency y Units (lista de pruebas compartidas).
- **Corrección (`9a27366`):** la prueba de downgrade se ejecuta sobre `0005`
  (`tests/integration/conftest.py`) con la misma aserción; las dos guardas declaran en
  `spec_010_test_updates` las pruebas que 010 actualiza, sin cambiar las aserciones de producto,
  contratos ni migraciones; el runner escribe `(limpio)` cuando no hay cambios y quita rutas de
  temporales, venv y usuario.
- **Revisión de las pruebas modificadas respecto de `origin/develop`:** son ampliaciones por el
  sexto catálogo, la cabeza `0006` o la revisión fijada; no se encontró ninguna que debilite una
  garantía.
- **Verificado sobre el código de `9a27366`:** `pytest` de `test_migration_0005.py`,
  `test_currency_acceptance.py`, `test_units_acceptance.py`, `test_time_zones_acceptance.py` y la
  prueba de 0003 fijada en `conftest.py`: **217 passed**; `ruff format --check .`, `ruff check .` y
  `mypy` PASS; `git diff --check origin/develop` en 0 con la evidencia regenerada.
- **No ejecutado por el Builder:** la suite completa tras la corrección (la corre el coordinador).

## Revisión independiente

El registro vigente de la revisión independiente atestada es `specs/010-time-zones/reviews.jsonl`,
consultable con `node .ai-native/ai-native.mjs sdd review status 010-time-zones --base
origin/develop`. Los apartados siguientes sobre OpenCode son historial y no cubren la revisión
actual.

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

## Revisión independiente posterior: CHANGES_REQUESTED y correcciones (`ca4c773`)

Una revisión independiente sobre `f381ce7` pidió cambios (registrada en
`specs/010-time-zones/reviews.jsonl`, que el Builder no editó ni commiteó). Correcciones en
`ca4c773`; **pendiente de una nueva revisión independiente**, el Builder no las aprueba.

1. **HIGH - `tzdata` sin declarar:** se declara en `dependencies` de `pyproject.toml`
   (`constraints.txt` ya lo fijaba en `tzdata==2026.5`), con prueba de contrato. Reproducido antes
   del arreglo en `python:3.14-slim`: 1 failed (`ModuleNotFoundError: tzdata`), 50 passed.
2. **MEDIUM-HIGH - edición tzdb equivocada:** `runtime.tzdb_version` sigue el orden de `zoneinfo`
   zona por zona (`TZPATH` y, si falta, el paquete) sobre las zonas `active`. Lee `tzdata.zi` o
   `+VERSION` del sistema; es `null` si la fuente no declara edición o hay varias. El puerto
   `ZoneRuntime.tzdb_version` recibe ahora esas zonas; cambia la descripción del campo en el OpenAPI
   (no su forma). Pruebas con árboles de sistema sintéticos en
   `tests/unit/timezones/test_temporal_engine.py`. En el contenedor: `2026f` con datos de sistema
   (paquete `2026e`) y `2026e` sin ellos.
3. **MEDIUM - `diff` (RF-11):** muestra cambios de `source` en asociaciones, nombra los campos
   cambiados de una localización y la línea `tzdb` solo aparece (y cuenta) si cambian versión, perfil
   o archivos respecto del último snapshot aplicado. Pruebas v1 -> v2 en
   `tests/unit/timezones/test_diff.py` y por CLI sobre Postgres en `test_incorporation.py`. El `diff`
   sigue sin mostrar cambios que sean solo de `provenance` o de versiones de dependencias.
4. **LOW - alias de respaldo del renombre:** el dominio exige la escritura exacta, como el trigger de
   0006 (RF-5 prohíbe cambiar la escritura de un alias publicado y RF-14 conserva la oficial), con
   prueba en ambas capas. La migración no cambió.
5. **LOW - código sin uso:** quitados `current_by_key` y `available_zones`.

**Límite conocido:** la edición se lee del disco; si el sistema actualiza tzdb con el proceso en
marcha, las zonas ya cacheadas por `zoneinfo` siguen siendo las anteriores hasta reiniciar.

### Verificado sobre `ca4c773`

- Windows, Python 3.14.11: `pytest tests/unit/timezones tests/contract/timezones
  tests/integration/timezones tests/acceptance/test_time_zones_acceptance.py` (56 + 11 + 15 + 2)
  junto con `test_packaged_schema.py`, `test_architecture_contract.py`, `test_module_contract.py` y
  `test_composition_root.py`: **171 passed**.
- `pytest tests/contract` (completo), `test_runbook.py`, `test_runbook_units.py` y
  `units/test_dependency_direction.py`: **564 passed**; `sdd validate 010-time-zones`: PASS.
- Guardas `test_14` de `test_currency_acceptance.py` y `test_units_acceptance.py`: **2 passed**.
- Linux, contenedor descartable `python:3.14-slim` instalado con `constraints.txt`:
  `tests/unit/timezones` y `tests/contract/timezones`: **67 passed**.
- `ruff format --check .`, `ruff check .`, `mypy` (321 archivos) y `git diff --check
  origin/develop`: PASS.
- `python tools/acceptance/time_zones_acceptance.py --base origin/develop`: exit 0, sin cambios
  pendientes en archivos versionados (solo `.serena/` y `reviews.jsonl` sin seguimiento).
- **No ejecutado:** la suite completa ni el workflow de GitHub Actions (el contenedor no es el
  runner `ubuntu-24.04`).

## Decisiones humanas aplicadas

Decididas por el responsable humano y comunicadas al Builder por el coordinador, sobre los dos
puntos que `14472be` dejaba abiertos. **Pendientes de revisión independiente.**

- **A - Perfil `tzdb-iana-v1` (spec D-1, `brief.md`, `entrega-prep.md`, descripción del schema):** un
  nombre de `zone.tab`/`zone1970.tab` es zona canónica propia, con su `timezone_id` y asociación de
  país, aunque tzdb lo defina como `Link`; solo son alias los `Link` cuyo nombre no está en esas
  tablas, con cadenas resueltas hasta el primer nombre canónico. La derivación la hace PREP:
  Reference no puede verificarla.
- **B - Reference lo hace cumplir (RF-7, RF-9, D-8):** incorporación y `diff` rechazan un
  `tzdb.profile` distinto de `tzdb-iana-v1` (también `const` en las dos copias del schema; por la CLI
  lo rechaza primero el schema, en `/tzdb/profile`) y una asociación país-zona nueva con país
  `inactive`. Las vigentes se conservan. Rechazo atómico, sin cambios de migración. Pruebas en
  `tests/unit/timezones` e `integration/timezones/test_incorporation.py`. El ejemplo publicado y el
  que generan los fixtures siguen idénticos y válidos.

**Coherencia de A con los datos reales** (script local no versionado, paquete `tzdata` 2026.5, IANA
2026e, `tzdata.zi` + `zone.tab` + `zone1970.tab`): 344 `Zone` sin `Factory` + 106 nombres de las
tablas que son `Link` = 450 canónicos y 147 alias; sin solapamiento, ciclos ni cadenas de `Link`.

**Por confirmar antes de publicar el paquete mundial** (consecuencias de la regla, sin cambios del
Builder): `Iceland` queda como alias de `Africa/Abidjan` y `Atlantic/Jan_Mayen` de `Europe/Berlin`
(destino publicado de su `Link`, y el destino de un alias es inmutable); `NO`, `SE`, `DK` o `IS`
quedan con dos zonas por la unión de `zone.tab` y `zone1970.tab`.

### Verificado sobre `552e6b6`

- Windows: `tests/unit/timezones` (62), `contract/timezones` (11), `integration/timezones` (18) y
  la aceptación de Time Zones (2): **93 passed**.
- `tests/contract` completo, `test_runbook.py`, `test_runbook_units.py` y
  `units/test_dependency_direction.py`: **564 passed** (22 min).
- Linux, contenedor `python:3.14-slim`: unit y contract de timezones, **73 passed**.
- `ruff format --check`, `ruff check .`, `mypy` (321 archivos), `git diff --check` contra
  `origin/develop` y `sdd validate 010-time-zones`: PASS.
- Aceptación `--base origin/develop` desde árbol limpio (solo `.serena/` y `reviews.jsonl` sin
  seguimiento): exit 0.
- Guardas `test_14`: **FALLAN contra `origin/develop` `ebdfd19`** (ver abajo). Contra la base de la
  rama `27189dc`, la de Units pasa; la de Currency tiene la base fija, así que se reprodujeron a
  mano sus dos comandos, con resultado dentro de lo permitido.
- **No ejecutado:** la suite completa ni el workflow de GitHub Actions.

## BLOQUEO para integrar: `origin/develop` avanzó (009 mergeada)

Detectado al regenerar la evidencia: `origin/develop` pasó de `27189dc` a `ebdfd19` (PR #21,
`009-administrative-subdivisions`). Esta rama no lo contiene y **no se hizo merge ni rebase**.

- **Colisión de migración:** `develop` tiene `0006_subdivisions.py` y esta rama
  `0006_time_zones.py`, ambas `revision = "0006"` con `down_revision = "0005"`.
- **Conflictos:** `git merge-tree` marca conflictos en `app.py`, `bootstrap.py`,
  `release/orchestrator.py`, `architecture.json`, `docs/dependency-graph.json`, `pyproject.toml`,
  `docs/operacion.md`, `docs/desarrollo.md` y pruebas compartidas.
- Las guardas `test_14` fallan porque comparan contra la punta de `develop` y aquí faltan los
  archivos de 009.
- La evidencia registra `git base (origin/develop): ebdfd19`: es la referencia en el momento de la
  corrida, no la base de la rama (`27189dc`).
- Falta: integrar `develop`, renumerar la migración de Time Zones (0007 sobre 0006), actualizar
  grafo, listas de catálogos y guardas, y volver a verificar y revisar.

## Etapas y pendientes

- **E1 Diseño y contratos:** PASS.
- **E2 Implementación Reference y aceptación local:** PASS (fixtures sintéticos; no catálogo mundial).
- **E3 PREP y paquete mundial versionado:** PENDING (fuera de alcance).
- **E4 Importación y aceptación integrada:** PENDING (fuera de alcance; sin consumidores reales).
- **Decisiones humanas:** revisar/aprobar el diff y el merge; aprobar el resto del perfil
  `tzdb-iana-v1` (ver «Por confirmar») y la
  política de alias inmutable/renombre con alias; decidir si E3 incluye localizaciones `es` opcionales.
- **Próximo paso:** PREP implementa el contrato de `entrega-prep.md` y genera el paquete mundial
  versionado; luego se importa en entorno local/gi-dev para E4.
