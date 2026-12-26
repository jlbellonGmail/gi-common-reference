# Plan 010 - Time Zones (etapa Reference)

- **Estado:** aprobado para implementación local (2026-12-17; derivado de la spec, mismo alcance).
- **Spec:** [spec.md](spec.md)
- **Perfil:** `python-service` (misma estructura hexagonal que `units`/`currencies`).
- **Base:** `origin/develop` `ebdfd19` (001-009 mergeadas, integradas por merge; el plan se inició sobre
  `27189dc`, antes de 009).
- **Rama/worktree aislado:** `feature/010-time-zones` en `D:\Proyectos\worktrees\gi-common-references\feature-010-time-zones`.

## Arquitectura

```text
timezones/interfaces (HTTP /v1/time-zones*, CLI incorporate|diff)
  -> timezones/application (incorporate, diff, queries search/resolve/publication)
     -> timezones/domain (model, catalog puro, snapshot A/B/C/D, digest, ports)
        <- timezones/infrastructure (Postgres repository/reader, snapshot_reader, runtime zoneinfo)
```

Dependencias: `locales` y `countries` solo por datos (FK a `locale*`/`country*`, lectura de sus
snapshots); ningún módulo anterior importa `timezones`.

## Decisiones

| # | Decisión | Cubre |
|---|---|---|
| D1 | `timezone_id` UUID viaja en snapshot; nunca se genera. `iana_name` único case-insensitive. | RF-2, RF-3 |
| D2 | Snapshot completo JSON: `tzdb`, `provenance`, `timezones`, `aliases`, `country_timezones`, `localizations`; digest canónico igual a 001. | RF-9, RF-10 |
| D3 | Alias apunta directo a `timezone_id` (sin cadenas); trigger/FK y unicidad; alias publicado no se borra ni cambia destino. | RF-5, RF-6, RF-10 |
| D4 | `kind` inmutable; renombre de `iana_name` solo si el anterior queda como alias del mismo id. | RF-4, RF-5 |
| D5 | Migración 0007 (sobre 0006, Subdivisions): `timezone_snapshot`, `timezone`, `timezone_alias`, `country_timezone`, `timezone_locale`; constraints/triggers; grants reader SELECT / loader mínimo; release de relaciones por snapshot. | RF-1, RF-7, RF-8, RF-23 |
| D6 | Búsqueda en aplicación sobre vistas de sesión (lector SQL e in-memory comparten semántica): normalización NFKD sin diacríticos + casefold, tokens AND sobre canónico/alias/label/search_terms del locale; orden binario por `iana_name` + `timezone_id`; paginación `limit` 1..200, `offset>=0`. | RF-14 |
| D7 | Fallback de etiqueta: sin localización para el locale pedido se devuelve `iana_name` con `label_fallback=true`; sin `locale_id`, `label=iana_name` y `label_fallback=false`. | RF-19 |
| D8 | Motor temporal existente: `zoneinfo` (stdlib) expone `engine`, `tzdb_version` si hay metadato y `available(name)`; metadatos informan `compatible`/`unavailable_zones`; no se calculan offsets en Reference. | RF-12, RF-22 |
| D9 | `TimeZoneLocale` opcional, sin CLDR ni política de locales obligatorios; localizaciones nuevas requieren locale existente/activo. | RF-8, D-2 |
| D10 | Diff de solo lectura reutiliza el plan puro; imprime altas/cambios/relaciones. | RF-11 |
| D11 | Aceptación local con Postgres + Alembic + CLIs subproceso + API compuesta con `reference_reader` y evidencia sha256; sin UI nueva. | CA-10 |
| D12 | Transición del release: `OPTIONAL_CATALOGS = {"timezones"}` en `release/manifest.py` es el único lugar. El manifiesto informa `omitted`; el orquestador no los ejecuta, avisa y los resume `OMITIDO`. El orden sigue saliendo del grafo; un omitido no vuelve `provisional` a nadie (el release no lo cambia) y ningún obligatorio depende de él (prueba contra el grafo real). Análisis de compatibilidad en la spec. | RF-24, CA-13 |
| D13 | Excepciones de alias (D-1): lista cerrada en `entrega-prep.md` que aplica PREP. Reference no cambia código, schema ni migración: omitir y agregar después ya es válido, y la inmutabilidad de lo publicado no cambia. | CA-14 |

## Datos (migración 0007)

`timezone_snapshot` (PK versión, digest, `locale_snapshot_version` FK, `country_snapshot_version` FK,
`tzdb_version`, `tzdb_profile`, `tzdb_files jsonb`, `provenance`, `artifact`, `incorporated_at`);
`timezone` (PK uuid, `iana_name`, `kind`, `status`, versiones first/last, índices únicos case-insensitive);
`timezone_alias` (PK alias, FK timezone, `first_snapshot_version`, único case-insensitive);
`country_timezone` (PK país+zona, source, FKs a Country y TimeZone);
`timezone_locale` (PK zona+locale, label, search_terms text[], source, FKs a TimeZone y Locale).
Triggers: snapshot/alias inmutables (update/delete/truncate); zona sin delete/truncate ni cambio de
identidad/kind; alias nunca colisiona con nombre canónico (ambas direcciones).

## Contrato con PREP (E3)

Ver [entrega-prep.md](entrega-prep.md). El perfil `tzdb-iana-v1` define archivos, derivación de
zonas/alias/países, hashes y reconciliación. En esta etapa solo hay fixtures sintéticos; el ejemplo
`contracts/time-zones-snapshot.v1.example.json` no es productivo.

## Verificación

`pytest tests/unit/timezones tests/integration/timezones tests/contract/timezones tests/acceptance/test_time_zones_acceptance.py`,
`python tools/acceptance/time_zones_acceptance.py`, contratos de arquitectura/composición/fronteras,
`pytest tests/unit/release tests/integration/test_release_incorporation.py` (con y sin `timezones`),
006 actualizado,
`ruff format --check .`, `ruff check .`, `mypy`, `sdd validate 010-time-zones`, `hitl --base develop`
y revisión independiente acotada al diff (`sdd review`).
