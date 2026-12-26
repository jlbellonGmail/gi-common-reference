# Aceptación de 009 Administrative Subdivisions (REFERENCE, fixtures sintéticos)

Esta aceptación verifica la etapa REFERENCE de Administrative Subdivisions con **fixtures
sintéticos claramente no productivos** (`tests/fixtures/subdivisions.py`). **No cubre la
obtención del catálogo mundial, la importación real de ISO 3166-2 ni aceptación de
producción**. La incorporación del snapshot mundial PREP v1 aprobado se verifica aparte en
[`prep-v1/README.md`](prep-v1/README.md) (REFE-11, 2026-12-25).

## Cómo ejecutarla

```text
pytest -q tests/unit/subdivisions tests/contract/test_subdivision_snapshot_contract.py tests/contract/test_subdivisions_api.py tests/integration/subdivisions tests/acceptance/test_subdivisions_acceptance.py
```

La aceptación transversal actualizada (catálogos del grafo: siete tras la spec 010) se ejecuta
con:

```text
pytest -q tests/acceptance/test_cross_module_acceptance.py -p no:cacheprovider
```

Requiere Docker (Postgres 16 testcontainers) y, para las pruebas que lanzan CLI como
subproceso, una instalación editable del worktree (o `PYTHONPATH` apuntando a su `src`).

## Cobertura ejecutada

| Criterio | Evidencia ejecutada |
| --- | --- |
| CA-1 integridad y códigos | `test_catalog.py`, `test_incorporation_and_constraints.py` (formato, prefijo país, exclusión temporal, FK, CHECK, privilegios), `test_subdivisions_api.py` |
| CA-2 identidad, retiro e historia | v1/v2 con `subdivision_id` estable, retiro de AR-J con sucesor AR-SF, `valid_from`/`valid_to`, recodificación declarada, BD sin `DELETE` |
| CA-3 búsqueda, homónimos y fallback | `test_subdivisions_api.py` (acentos/mayúsculas, código, alias, mundo con `country_alpha2`, paginación, fallback `fr → en`) y consumidor de prueba en `test_subdivisions_acceptance.py` |
| CA-4 cobertura y perfil | `complete` (AR/US/CA/TW/NA), `pending` (PR), `not_applicable` (AQ/BV) con justificación; perfil empaquetado y rechazo de categoría excluida; país con todas sus subdivisiones retiradas sigue `complete` y la consulta histórica `?snapshot_version=` es coherente (`test_all_retired_country_keeps_complete_coverage_and_historical_query`) |
| CA-5 contratos | OpenAPI publicado = generado = servido; solo GET; 422 vs 404; catálogo vacío; `reference_reader` |
| CA-6 snapshot reproducible/atómico | CLI `incorporate`/`diff` como subproceso, v1 no-op al repetir, v2 con identidades conservadas, v3 inválido rechazado con huella SQL idéntica, recodificación v3 en integración con código histórico no resoluble |
| CA-7 grafo y regresiones | `docs/dependency-graph.json` con `subdivisions → locales, countries` (regions transitiva); aceptación transversal de los catálogos del grafo (siete tras la spec 010); pruebas de frontera/arquitectura y suites relacionadas |
| CA-8 p95 búsqueda | medición sintética documentada abajo (objetivo p95 ≤ 200 ms cumplido en la ejecución local registrada) |
| CA-9 consumidor/UI | consumidor de prueba HTTP (búsqueda → selección con `country_id` → invalidación al cambiar de país → resolución/fallback). **Aceptación visual en una app consumidora: PENDIENTE** (no existe consumidor frontend reutilizable en este repositorio; no se creó app ni se amplió el Design System) |
| CA-10 revisión independiente | ver `specs/009-administrative-subdivisions/status.md` |

## Medición p95 de búsqueda (CA-8)

- **Endpoint/servicio medido:** `list_subdivisions` (servicio de aplicación con lector
  `PostgresSubdivisionReader` y `reference_reader`), `limit=20`, `offset=0`, `locale_id=en`.
- **Dataset:** fixture sintética con 1.015 subdivisiones activas/inactivas, 2 locales
  obligatorios activos (`en`/`es`) y ~1.015 alias; 8 países con cobertura declarada.
- **Consulta:** mezcla determinista de 5 textos (`"sintetica 5"`, `"synthetic prov"`,
  `"sp12"`, `"cordoba"`, `"ar-"`).
- **Volumen y concurrencia:** 20 solicitudes de calentamiento concurrente fuera de la medición
  (para establecer y calentar el pool de 4 conexiones y los statements preparados) + 200
  solicitudes con `ThreadPoolExecutor(max_workers=4)`.
- **Entorno:** Windows local (`D:\proyectos`), Python 3.14.11, Postgres 16-alpine en
  testcontainers (Docker Desktop), proceso de prueba local y guard de red de la suite.
- **Resultado registrado (2026-12-17, lector `reference_reader`, 4 hilos):** p95 ≈
  **96,53 ms**, mediana ≈ **47,93 ms**, máximo ≈ **135,41 ms** (200 solicitudes; búsqueda
  sobre el índice denormalizado `names_text`/`aliases_text`/`sort_names` mantenido por la
  incorporación, desempate por locale efectivo, statements preparados y una lectura conjunta
  de contexto por request). Ejecución previa de la misma prueba: p95 ≈ 60,87 ms. La prueba
  falla si p95 > 200 ms.
- **Límites:** la fixture pequeña **no prueba escala mundial real** (el catálogo ISO 3166-2
  completo y su distribución de alias/traducciones los aporta PREP). La medición es
  server-side en este entorno local, no un benchmark de producción ni de Supabase remoto;
  no hay CI Linux en este repositorio (la política efectiva no define workflow CI).

## Pendientes declarados

- Aceptación visual/teclado en un consumidor frontend reutilizable: **pendiente**.
- Dataset mundial real: su incorporación verificada con la CLI real y PostgreSQL
  descartable está en [`prep-v1/README.md`](prep-v1/README.md); la incorporación en Supabase
  `gi-dev` (migración `0006`, evidencia y bloqueo pendiente de la prueba con
  `reference_reader`) está en [`gi-dev/README.md`](gi-dev/README.md). Aceptación de producción
  y release: **no tocados**.
