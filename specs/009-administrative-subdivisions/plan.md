# Plan 009 — Administrative Subdivisions

- **Estado:** implemented / pendiente aprobación humana
- **Spec:** [spec.md](spec.md)
- **Brief:** [brief.md](brief.md)
- **Perfil:** `python-service`; estructura hexagonal como `001`–`005`.

## Hitos y dependencias

1. **H1 — Brief, spec, plan, perfil y decisiones.** Modelo conceptual, perfil de selección
   por país (`selection-profile.v1.json`), contratos y límites. Sin dependencias.
2. **H2 — Migración 0006 y fronteras.** Tablas `subdivision_snapshot`, `subdivision`,
   `subdivision_locale`, `subdivision_alias`, `subdivision_coverage`,
   `subdivision_recoding`; constraints, triggers, inmutabilidad, privilegios;
   `architecture.json`, `pyproject.toml` package-data y `docs/dependency-graph.json`.
   Depende de H1.
3. **H3 — Dominio, snapshot, perfil y digest.** `subdivisions/domain`: modelo, códigos,
   normalización de búsqueda, digest canónico con paridad Locale, admisión A/B/C/D,
   validación pura del catálogo y plan de cambios, diff. Depende de H2 (esquema) y H1.
4. **H4 — Infraestructura e incorporación.** Lector de schema/política/perfil, repositorio
   Postgres transaccional con locks exclusivo de subdivisions y compartidos de locales y
   countries, lector Postgres con búsqueda normalizada y fallback SQL, CLI `incorporate` y
   `diff`. Depende de H2, H3.
5. **H5 — API pública y composición.** FastAPI read-only `/v1/subdivisions*` con rutas
   estáticas antes de dinámicas, OpenAPI propio, despacho en `app.py`, bootstrap,
   contratos publicados. Depende de H4.
6. **H6 — Pruebas y aceptación transversal.** Unitarias de dominio/búsqueda/rechazos,
   integración Postgres de invariantes/incorporación/lector, contrato API/OpenAPI/schema,
   fixtures sintéticos, aceptación caja negra con snapshot válido e inválido, medición p95
   documentada, actualización de aceptación transversal 006 y pruebas de frontera/grafo.
   Depende de H5.
7. **H7 — Documentación, revisión independiente y cierre.** README, docs de operación y
   desarrollo, `status.md` con evidencia real, revisión independiente y correcciones, PR en
   borrador si está autorizado. Depende de H6.

## Decisiones de diseño

| # | Decisión | Motivo / alternativa descartada |
| --- | --- | --- |
| D1 | `subdivision_id` UUID que viaja en el snapshot; el sistema no lo genera ni lo recalcula | Igual que Countries/Locale; un UUID derivado del código rompería ante recodificación |
| D2 | Un único JSON completo por snapshot, digest SHA-256 canónico, admisión A/B/C/D | Detecta omisiones; reenvío idempotente; reutiliza contrato y vectores de Locale |
| D3 | `iso_code` texto con CHECK `^[A-Z]{2}-[A-Z0-9]{1,3}$` y trigger diferido de coherencia con `country.alpha2` | El prefijo ISO debe coincidir con el país que se posee en Countries |
| D4 | Unicidad vigente por `EXCLUDE USING btree (iso_code WITH =) WHERE status='active'` diferida + exclusión temporal `btree_gist` sobre `[valid_from, valid_to)` | Sin colisiones activas y permite reutilizar un código en períodos no solapados con historia |
| D5 | Vigencia tipada: `valid_from date NOT NULL`, `valid_to date NULL`; `active` exige `valid_to IS NULL`, `inactive` fecha posterior | Hace explícita la vigencia y el retiro lógico; evita estados ambiguos |
| D6 | Categorías: la base protege forma (no vacía, sin espacios al borde); pertenencia a incluidas/excluidas del perfil efectivo por país validada en dominio. Un override por país gobierna sus categorías incluidas (reemplaza al default) conservando las exclusiones globales | El perfil es política versionada y puede evolucionar por snapshot sin migrar el CHECK; un override debe restringir de verdad (no unión con el default) |
| D7 | `subdivision_locale` única por `(subdivision_id, locale_id)`, con `name_normalized`; sin textos en `subdivision` | Cumple contrato de localización de 001 y permite búsqueda sin acentos en SQL |
| D8 | Alias en tabla propia asociado a identidad existente, con `normalized_alias` y unicidad normalizada por subdivisión/locale | Búsqueda por alias sin duplicar identidades ni textos en `subdivision` |
| D9 | Cobertura histórica por `(snapshot_version, country_id)` inmutable; el snapshot declara cobertura de todos los países de Countries. `complete` exige al menos una subdivisión publicada (activa o retirada); un país con todas retiradas sigue `complete`. `/coverage` acepta `snapshot_version` opcional para consultar esa versión histórica | Permite consultar cobertura por versión, evita cobertura implícita y mantiene coherente el retiro total de un país sin recalcular versiones pasadas |
| D10 | Política de locales obligatorios propia (`en`, `es`) y perfil de selección propio (`selection-profile.v1.json`) empaquetados | Cada catálogo versiona su política; no acopla a archivos de otros catálogos |
| D11 | Fallback de nombre de lectura pedido → `en` → `es`; se devuelven `name_locale_id`, `name_locale_code`, `name_is_fallback` | Requisito de autocompletado y transparencia de idioma efectivo; distinto de Countries que no usa fallback |
| D12 | Búsqueda SQL con filtro/ranking normalizado y paginación `limit`/`offset` con total; desempate `name_normalized`, `iso_code`, `subdivision_id` | Determinismo, p95 acotado y contrato simple; normalización en Python al incorporar evita extensión `unaccent` |
| D13 | Sucesores 0..N en arreglo `uuid[]` ascendente con checks y constraint trigger diferido de existencia y detección de ciclos en dominio | Expresa continuidad territorial sin relación jerárquica; no hay jerarquía interna |
| D14 | Recodificación declarada con traza inmutable y reasignación explícita de códigos históricos/ajenos | Identidad estable ante cambios de código; auditoría y rechazo de cambios silenciosos |
| D15 | API `/v1/subdivisions*` con OpenAPI propio, read-only, rutas `/resolve` y `/coverage` antes de `/{id}` | Evita conflictos de rutas y cambios en contratos existentes |
| D16 | Locks: exclusivo `gi-common-reference.subdivisions.incorporation`, compartidos sobre locales y countries | Consistencia de referencias durante validación e incorporación |
| D17 | Revisión independiente con subagente revisor en contexto aislado; sin él se registra `REVIEW_PENDING` | Regla SDD de revisión separada |
| D18 | Sin UI nueva: el repo no contiene consumidor frontend reutilizable; aceptación de interacción se hace con consumidor de prueba por HTTP y la aceptación visual se declara pendiente | No crear aplicación nueva ni ampliar Design System |
| D19 | `country_id` de una subdivisión publicada es inmutable: cambiar de país exige nueva identidad o sucesores declarados; se protege en dominio, trigger de identidad y ausencia de `UPDATE` en GRANT | Evita inferir continuidad territorial en silencio y mantiene coherencia código-país |
| D20 | La búsqueda escapa comodines `LIKE` (`!`, `%`, `_` con `ESCAPE '!'`) y calcula `total` fuera de la página cuando `offset` excede el total | Evita comodines accidentales y mantiene el contrato de paginación |
| D21 | La base detecta ciclos de sucesores con constraint trigger diferido recursivo, además de la validación de dominio | Protege la invariante ante SQL directo del rol dueño/loader |
| D22 | Búsqueda con índice denormalizado en `subdivision` (`names_text`, `aliases_text`, `sort_names`) mantenido por la incorporación, statements preparados y `query_context` en una consulta; desempate por nombre normalizado del locale efectivo | Sostiene p95 ≤200 ms con concurrencia 4 sobre la fixture sin unnest/joins de nombres y alias en cada request; no expone columnas internas |
| D23 | Cobertura con todas las subdivisiones retiradas sigue `complete` (al menos una fila publicada) y `/coverage` acepta `snapshot_version` histórica | Certifica cobertura del perfil sin recalcular versiones pasadas; la consulta histórica lee la fila inmutable de esa versión |

## Datos (migración 0006, schema `reference`)

- `subdivision_snapshot`: versión PK, digest, `locale_snapshot_version`,
  `country_snapshot_version` (declarada), `country_current_snapshot_version`,
  `required_locales_version`, `selection_profile_version`, `provenance`, `artifact`,
  `incorporated_at`; inmutable.
- `subdivision`: `subdivision_id` PK, `country_id` FK, `iso_code`, `category`, `status`,
  `valid_from`, `valid_to`, `successor_subdivision_ids uuid[]` ascendente, índice de
  búsqueda denormalizado `names_text text`, `aliases_text text` (términos normalizados
  empaquetados con `chr(31)`) y `sort_names jsonb` (mantenido por la incorporación; nunca
  API pública), versiones de snapshots; triggers de inmutabilidad (incluido `country_id`),
  DELETE/TRUNCATE prohibidos, coherencia de prefijo, existencia y no-ciclo de sucesores,
  código ligado a recodificación.
- `subdivision_locale`: PK `(subdivision_id, locale_id)`, `name`, `name_normalized`;
  CHECK de recorte; FKs; sin texto en `subdivision`.
- `subdivision_alias`: PK `(subdivision_id, locale_id, alias)`, `normalized_alias` único por
  subdivisión/locale; CHECK de recorte; FKs.
- `subdivision_coverage`: PK `(snapshot_version, country_id)`, `status`, `justification`;
  CHECK de estado y justificación; inmutable.
- `subdivision_recoding`: PK `(subdivision_id, snapshot_version)`, `previous_iso_code`,
  `new_iso_code`, `provenance`, formatos y cambio efectivo; inmutable.
- Privilegios: `reference_reader` solo `SELECT`; `reference_loader` `SELECT`/`INSERT` y
  `UPDATE` de columnas mutables; nada para `PUBLIC`, `anon`, `authenticated`.
- `btree_gist` se asegura con `CREATE EXTENSION IF NOT EXISTS btree_gist` (ya usada por 0004).

## Perfil de selección v1

Archivo empaquetado `subdivisions/infrastructure/selection-profile.v1.json`:

- Categorías incluidas por defecto: `province`, `state`, `canton`,
  `administrative_region`, `federal_district`, `territory`, `autonomous_city`,
  `autonomous_region`, `region`, `special_municipality`, `prefecture`.
- Categorías excluidas por defecto: `department`, `municipality`, `locality`, `commune`,
  `district`, `parish`, `borough`, `county`.
- Overrides por país (`alpha2` como guarda, validado contra Countries): AR incluye
  `province`/`autonomous_city` y excluye niveles inferiores; US incluye
  `state`/`federal_district`/`territory`; CA incluye `province`/`territory`; TW incluye
  `special_municipality`/`province`; NA incluye `region`. Para el resto rige el perfil
  por defecto; si el resultado es vacío, la cobertura debe declararlo `not_applicable` con
  justificación. El perfil no afirma cobertura mundial completa.

## Incorporación y diff

`python -m gi_common_reference.subdivisions.interfaces.cli incorporate <archivo>` y
`diff <archivo>`. Una transacción con locks, schema/digest, clasificación A/B/C/D, contexto
(locale snapshot, countries snapshot declarado, perfil), identidad/completitud, códigos y
recodificaciones, ciclo de vida/vigencia/sucesores, perfil/categorías, localizaciones y
alias, cobertura, procedencia; escritura en orden fijo (snapshot → subdivisiones → recodings
→ nombres → alias → cobertura → touches) → `SET CONSTRAINTS ALL IMMEDIATE` → commit. Cualquier
fallo: rollback y salida 1; error operativo: 2.

## API y pruebas

- Endpoints del plan/spec; errores estables; OpenAPI publicado en
  `contracts/subdivisions-api.v1.openapi.json`.
- Unitarias: normalización/búsqueda, digest, admisión, validación de catálogo y rechazos,
  perfil, diff, consultas con repositorio en memoria.
- Integración Postgres: constraints/triggers SQL directas, incorporación válida/idempotente/
  atómica/rechazos, retiro, sucesor, recodificación, cobertura, lector SQL = dominio,
  privilegios y locks.
- Contrato: API real con `reference_reader`, OpenAPI, schema publicado = empaquetado,
  composición, arquitectura, grafo, aceptación transversal actualizada.
- Aceptación de fixtures: snapshot v1/v2, inválido atómico, p95 con volumen y concurrencia
  documentados, consumidor de prueba; evidencia en `acceptance/subdivisions/`.

## Criterios de cierre

Todos los gates aplicables PASS o declarados explícitamente (`pytest`, `ruff format
--check`, `ruff check`, `mypy`, `sdd validate`, `hitl`, revisión independiente, evidencia
p95, PR en borrador si corresponde). Merge y aprobación humana quedan fuera del agente.

## Riesgos

- El dataset mundial real puede exceder la fixture y exigir índices adicionales para p95; se
  documentan volumen y límites de la medición y no se declara cobertura mundial.
- Los `alpha2` usados como guarda del perfil pueden cambiar por recodificación de Countries;
  un snapshot posterior del perfil requerirá actualizar la política versionada.
- La aceptación visual en un consumidor frontend no existe en este repositorio; queda
  declarada pendiente si no se dispone de un consumidor reutilizable.
