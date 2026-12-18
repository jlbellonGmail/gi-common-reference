# Spec 009 — Administrative Subdivisions

- **Estado:** implemented / pending human approval (modelo DeepSeek V4.1 Flash 1214, ejecución autónoma acotada; HITL final y merge son decisión humana)
- **Tipo:** Feature (catálogo global de Reference, REFE-08)
- **Depende de:** `001-locales` (identidad `locale_id`, convención `status`, localización y snapshots), `003-countries` (identidad `country_id`, `alpha2` y snapshot declarado).
- **Dependencia transitiva:** Regions/Subregions (002) a través de Countries; no hay dependencia directa ni ciclo.
- **Habilita:** etapa PREP/importación mundial posterior (no incluida en esta feature); consumidores que persisten `subdivision_id`.
- **No modifica:** `001`–`008` en comportamiento; esta feature es aditiva y registra sus propias aceptaciones transversales.

## Contexto y objetivo

`subdivisions` es el catálogo global y canónico de subdivisiones administrativas principales
(provincias, estados, cantones, regiones administrativas nacionales, territorios y distritos
federales cuando correspondan) de `gi-common-reference`. Da a cada subdivisión una identidad
GI estable (`subdivision_id`), su código ISO 3166-2 completo, su país, categoría, estado y
vigencia, nombres por `locale_id` y alias verificados de búsqueda. Se consume solo lectura
mediante contratos públicos versionados y se actualiza únicamente por snapshots aprobados,
versionados, atómicos y trazables.

### Alcance funcional

- Catálogo GLOBAL sin `tenant_id`, sin CRUD público.
- Profesional administrativo excluido inicialmente: departamentos, municipios, localidades y
  niveles inferiores; no se importa todo ISO 3166-2 indiscriminadamente.
- Perfil de selección por país versionado y empaquetado que documenta categorías incluidas y
  excluidas. Si una exclusión deja un país sin subdivisiones elegibles, la cobertura del país
  es `not_applicable` con justificación explícita.
- Las regiones administrativas nacionales son subdivisiones ISO 3166-2; no son Regions ni
  Subregions UN M49.
- Cobertura por país y versión de snapshot: `pending`, `complete` (para el perfil) o
  `not_applicable`, siempre con justificación.

## Usuarios

- **Consumidores** (Persons, CRM, ERP, verticales y apps): autocompletan y seleccionan una
  subdivisión filtrando por país o en búsqueda mundial; almacenan `subdivision_id`; muestran
  nombre original y país; distinguen cobertura pendiente / sin subdivisiones aplicables / sin
  coincidencias.
- **Mantenedor del catálogo:** revisa snapshots, diff y cobertura antes de aprobar.
- **PREP** (etapa posterior): produce snapshots candidatos con provenance y perfil.
- **Auditor:** consulta versión vigente, cobertura histórica por snapshot y trazabilidad de
  recodificaciones.

## Modelo conceptual y relaciones

### Subdivision

| Campo | Significado | Regla |
| --- | --- | --- |
| `subdivision_id` | Identidad GI estable UUID | Inmutable, nunca reutilizada, independiente de código/nombre |
| `country_id` | País de Countries | Obligatorio, FK a `reference.country` |
| `iso_code` | Código ISO 3166-2 completo (`AR-B`, `US-CA`) | `^[A-Z]{2}-[A-Z0-9]{1,3}$`; prefijo coherente con `alpha2` del país |
| `category` | Categoría administrativa normalizada | Debe estar incluida y no excluida por el perfil del país |
| `status` | `active` / `inactive` | Convención común de 001; retiro lógico |
| `valid_from` | Inicio de vigencia | Fecha ISO `YYYY-MM-DD` |
| `valid_to` | Fin de vigencia | `NULL` si `active`; fecha `> valid_from` si `inactive` |
| `successor_subdivision_ids` | Continuidad territorial 0..N | Sin duplicados ni el propio id; solo en `inactive`; existen; sin ciclos |

Trazabilidad técnica por subdivisión: snapshot que la introdujo, snapshot en que obtuvo su
código vigente y último snapshot que cambió su contenido.

### SubdivisionLocale

`(subdivision_id, locale_id)` único; `name` no vacío y sin espacios en los bordes. No hay
textos dependientes del idioma en `Subdivision`. Política de locales obligatorios `en` y `es`
(propia del catálogo, versionada, por `locale_id`).

### Alias verificado

`subdivision_alias (subdivision_id, locale_id, alias, normalized_alias)`: alias asociado a la
identidad existente; no crea una subdivisión ni una identidad paralela. Único normalizado por
`(subdivision_id, locale_id)`; se conserva la escritura original para mostrar y se normaliza
(sin mayúsculas ni acentos) para buscar.

### Cobertura

`subdivision_coverage (snapshot_version, country_id, status, justification)`:
- `pending`: país incluido en el catálogo de Countries pero **sin ninguna** subdivisión publicada
  en ese snapshot (ni activa ni retirada); cobertura aún no iniciada.
- `complete`: país cubierto por el perfil v1 en ese snapshot, con **al menos una subdivisión
  publicada** (activa o retirada) y todas sus categorías admitidas por el perfil efectivo.
- `not_applicable`: país sin subdivisiones elegibles bajo el perfil (p. ej. solo niveles
  excluidos), sin filas de subdivisiones publicadas en ese snapshot.
- **País con todas sus subdivisiones retiradas:** si todas las subdivisiones publicadas de un
  país pasan a `inactive` en un snapshot posterior, su cobertura sigue siendo `complete` en
  ese snapshot (y en las anteriores): la cobertura certifica que el país fue cubierto por el
  perfil, no que hoy existan subdivisiones activas. No se convierte en `pending` ni en
  `not_applicable`; las filas retiradas se conservan y siguen resolubles por identidad,
  código vigente e historia. `complete` exige al menos una fila de subdivisión en el snapshot;
  un país sin filas con `complete` se rechaza.
- Toda entrada lleva justificación no vacía. Un snapshot declara cobertura para cada país
  presente en el catálogo de Countries vigente, de modo que no hay cobertura implícita.
  La cobertura es histórica e inmutable por `(snapshot_version, country_id)`: cada versión
  conserva su propia fila y la consulta histórica devuelve la fila de la versión pedida,
  sin recalcularla con las subdivisiones actuales.

### Recodificación y reasignación

- Un cambio de `iso_code` de una subdivisión publicada exige declarar una recodificación con
  provenance y conserva la identidad (`subdivision_id`); queda en tabla inmutable consultable
  internamente. Los códigos históricos no resuelven por la API pública.
- Reutilizar un código vigente o histórico de otra subdivisión exige declaración explícita de
  reasignación con provenance y el estado final no puede tener colisiones vigentes.

## Invariantes

- País, locale y subdivisión referenciados deben existir (constraints/FKs).
- `iso_code` válido y coherente con el `alpha2` del país; unicidad vigente diferida y sin
  solapamiento temporal de vigencias.
- Identidad estable ante renombre: cambiar `name` o alias no cambia `subdivision_id`.
  Cambio territorial: sucesores declarados o nueva identidad; nunca se infiere en silencio.
  Una subdivisión publicada tampoco cambia de `country_id` conservando su identidad.
- `inactive` consultable por id y por código vigente; excluido por defecto de sugerencias
  activas; sin borrado físico de filas, nombres, alias, cobertura ni historial.
- Sin jerarquía interna de subdivisiones en esta versión (`parent_subdivision_id` ausente).
- Constraints y triggers protegen status, formato, vigencia, sucesores, recodificación,
  inmutabilidad, omisiones y privilegios; el dominio repite las validaciones.

## Contratos públicos (v1)

Base: `/v1/subdivisions`. Todas las respuestas llevan `snapshot_version` del catálogo
consultado: la vigente (`null` con catálogo vacío) y, en `/coverage` con `snapshot_version`
explícito, la versión histórica pedida; salvo el documento OpenAPI. Errores con códigos
estables sin traducción: `{snapshot_version, error: {code, message}}`. No hay operaciones de
escritura (405).

1. `GET /v1/subdivisions`
   - Query: `q` (texto de búsqueda), `country_id` (UUID), `locale_id` (UUID existente),
     `status` (`active` por defecto, `inactive`, `all`), `category`, `limit` (1..100,
     default 20), `offset` (>=0, default 0).
   - Devuelve `{snapshot_version, data: [Subdivision], pagination: {limit, offset, total,
     has_more}, coverage: Coverage|null}`. `coverage` se incluye cuando se filtra por
     `country_id`. Orden: sin `q`, `iso_code` en orden binario (`COLLATE "C"`) y desempate
     `subdivision_id`; con `q`, relevancia (código exacto, nombre exacto, alias exacto,
     prefijo, contiene) y desempate por nombre normalizado del locale efectivo (el mismo que
     se muestra), `iso_code`, `subdivision_id`.
   - Búsqueda sin distinguir mayúsculas ni acentos; nombre mostrado en escritura original.
   - Fallback de nombre: `locale_id` pedido → `en` → `es`, indicando `name_locale_id`,
     `name_locale_code` y `name_is_fallback`. Si no se pide locale se usa `en` como efectivo.
   - Cada item incluye `subdivision_id`, `country_id`, `country_alpha2`, `iso_code`,
     `category`, `status`, `valid_from`, `valid_to`, `successor_subdivision_ids`, `name`,
     `name_locale_id`, `name_locale_code`, `name_is_fallback`.

2. `GET /v1/subdivisions/{subdivision_id}?locale_id=`
   - Resuelve activo o retirado por identidad. UUID mal formado o inexistente → 404
     `subdivision_not_found`; `locale_id` mal formado/inexistente → 422.

3. `GET /v1/subdivisions/resolve?code=...&locale_id=`
   - `code` formato ISO completo, insensible a mayúsculas (`ar-b` acepta); mal formado → 422
     `invalid_code`; devuelve el `active` si existe; si no, el `inactive` con mayor
     `codes_snapshot_version` (desempate `subdivision_id`). Códigos históricos → 404.
   - Ruta estática declarada antes que `/{subdivision_id}`.

4. `GET /v1/subdivisions/coverage?country_id=...&snapshot_version=...`
   - `country_id` obligatorio y UUID; inválido → 422 `invalid_country_id`. País inexistente
     en Countries → 404 `country_not_found`.
   - `snapshot_version` opcional: entero positivo; mal formado/no positivo → 422
     `invalid_snapshot_version`; versión no incorporada → 404 `snapshot_version_not_found`.
     Si se omite se consulta la versión vigente; si se indica se devuelve la cobertura
     histórica de esa versión (`snapshot_version` del sobre = versión consultada) sin
     recalcularla con el estado actual. La consulta histórica es coherente con la cobertura
     por versión: un país con todas sus subdivisiones retiradas sigue devolviendo `complete`
     en su versión vigente y en las históricas en que fue cubierto.
   - Devuelve `{snapshot_version, data: {country_id, status, justification}}`; sin snapshot o
     sin fila de cobertura para el país/versión → 404 (`snapshot_version_not_found` o
     `coverage_not_found`).
   - Estados: `pending` (sin subdivisiones publicadas en la versión), `not_applicable`
     (perfil sin subdivisiones elegibles, sin filas) y `complete` (al menos una subdivisión
     publicada, activa o retirada); distinguibles entre sí y de una búsqueda sin
     coincidencias (200 con lista vacía y `coverage` presente).

### Snapshot (frontera PREP ↔ Reference)

Documento JSON completo, versionado, sellado con `content_digest` SHA-256 canónico (mismos
vectores que Locale), con:
- `snapshot_version` positivo monótono; `content_digest`; `country_snapshot_version`
  declarado (incorporado y ≤ vigente); `selection_profile_version` (versión del perfil
  empaquetado); `provenance` (fuentes completas por rol `identity`, `names`, `coverage` y
  `aliases` si se usan; `unresolved_conflicts` vacío); `subdivisions`; `subdivision_names`;
  `subdivision_aliases`; `coverage`; `recodings`; `code_reassignments`.
- Reglas de admisión A/B/C/D contra historial, iguales a 001/002/003; reenvío idéntico es
  no-op; digest distinto misma versión o versión anterior → rechazo; fallo de validación deja
  el catálogo intacto (rollback).

## Requisitos no funcionales

- Determinismo y reproducibilidad (sin reloj); consultas de solo lectura.
- Sin red en runtime ni pruebas; sin IA en resolución productiva.
- Objetivo de búsqueda p95 ≤ 200 ms del lado servidor medido con dataset, volumen,
  concurrencia, entorno y límites documentados (una fixture pequeña no prueba escala mundial).
- Persistencia con constraints/triggers y privilegios mínimos (`reference_reader` solo
  `SELECT`; `reference_loader` sin `DELETE` ni `TRUNCATE`).
- Grafo de dependencias explícito; pruebas de frontera impiden imports cruzados e inversos.
- CI Linux según política efectiva del repositorio (no agregar Windows/macOS).

## Casos límite

- País sin subdivisiones aplicables (solo niveles excluidos) → `not_applicable` explícito.
- País pendiente → `pending`, búsqueda filtrada vacía con cobertura pendiente, distinta de
  sin coincidencias.
- Homónimos entre países → búsqueda mundial los devuelve con `country_id`/`country_alpha2`
  distinguibles y orden estable.
- Traducción faltante para locale existente → fallback `en`/`es` con idioma efectivo
  marcado; `locale_id` inexistente o mal formado → 422.
- Acentos y mayúsculas en nombre, alias o código → coincidencia normalizada, visualización
  original.
- Retirado consultable por id y por código; listado por defecto lo excluye; `status=all` o
  `inactive` lo incluye; nunca reaparece en sugerencias activas.
- Recodificación declarada conserva id; cambio de código no declarado, recodificación sin
  provenance, colisión de código vigente, sucesor inexistente/cíclico/duplicado, categoría
  excluida, locale inactivo en nombre nuevo, cobertura faltante o incoherente y delta/
  omisión de filas publicadas → snapshot rechazado atómicamente.
- `successor_subdivision_ids` en orden distinto en el snapshot es el mismo conjunto (no
  genera cambio); en `active` debe ser vacío; en `inactive` puede ser vacío.
- Catálogo vacío → listas vacías, versión `null`, 404 en detalle/resolve/coverage, nunca 500.

## Criterios de aceptación (fixtures sintéticos)

- CA-1. Integridad país/subdivisión/locale y formato/coherencia de códigos en dominio y DB.
- CA-2. Identidad estable, renombre sin cambio de id, retirados consultables y excluidos por
  defecto, sucesores/recodificación e historia.
- CA-3. Búsqueda por nombre/código/alias sin mayúsculas/acentos, homónimos, fallback con
  idioma efectivo, filtrado por país y mundial, relevancia y paginación deterministas.
- CA-4. Estados de cobertura `pending`, `complete`, `not_applicable` diferenciados y con
  justificación; perfil de selección aplicado y documentado.
- CA-5. Contratos OpenAPI válidos, compatibles y servidos iguales al publicado; errores
  estables (405 en escritura; 404 vs 422).
- CA-6. Snapshot de prueba incorporado localmente reproducible; inválido rechazado
  atómicamente; reintento es no-op; identidades conservadas.
- CA-7. Grafo correcto (subdivisions → locales, countries; regions transitiva; sin ciclos),
  aceptación transversal actualizada y sin regresiones en catálogos relacionados.
- CA-8. Medición p95 de búsqueda documentada (dataset, volumen, concurrencia, entorno y
  límites); objetivo ≤ 200 ms con la fixture de aceptación.
- CA-9. Aceptación visual con consumidor real si existe; si no, declarada pendiente y
  verificada con consumidor de prueba (sin crear app ni ampliar Design System).
- CA-10. Revisión independiente registrada y hallazgos resueltos; gate humano final sin
  merge.

## Supuestos

- S-1. La cobertura mundial real y el contenido ISO 3166-2 definitivo los produce PREP en
  una etapa posterior; esta feature entrega modelo, contratos, mecanismo y aceptación con
  fixtures sintéticos claramente marcados como no productivos.
- S-2. El perfil de selección v1 es política propia y versionada del catálogo; cambiarlo
  requiere decisión explícita y nueva versión.
- S-3. La revisión independiente se realiza con el subagente revisor en contexto separado;
  si no estuviera disponible se declararía `REVIEW_PENDING` en `status.md`.
