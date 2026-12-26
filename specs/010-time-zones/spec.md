# 010-time-zones - Catálogo global de zonas horarias IANA (etapa Reference)

- **Estado:** implementada en la etapa Reference (E1-E2); E3 PREP y E4 importación integrada quedan PENDING. Merge = decisión humana.
- **Tipo:** Feature (catálogo global de referencia).
- **Depende de:** `001-locales`, `003-countries` (identidades `locale_id` y `country_id`, snapshots y convenciones; no se modifican).
- **No depende de:** divisiones administrativas ni de módulos de negocio.
- **Habilita (contratos futuros, no implementados aquí):** Agendas, Pagos, Vigencia y preferencias de zona de tenant/persona/establecimiento.
- **Nivel SDD:** normal.
- **Antecedente:** REFE-08 (catálogo global de zonas horarias IANA para agendas, pagos online y vigencia; carga simple, autocompletado y composición entre módulos).
- **Fuentes primarias:** https://www.iana.org/time-zones, https://data.iana.org/time-zones/theory.html, https://data.iana.org/time-zones/tzdb/zone1970.tab; documentación oficial de PostgreSQL 16 (`timestamp with time zone`, `AT TIME ZONE`, catálogos) y stdlib `zoneinfo` como motor temporal existente.

## Contexto y objetivo

GI necesita una referencia global y estable de zonas horarias para que cada consumidor no invente
códigos, traducciones ni asociaciones país-zona. Time Zones **no** es un motor temporal ni una tabla
de transiciones: es el catálogo de identidad, nombres IANA, alias, asociaciones con Countries y
metadatos de publicación. Los offsets, DST, horas ambiguas e inexistentes los calcula un motor
mantenido compatible con tzdb (aquí, `python-zoneinfo`; PostgreSQL `timestamptz`/`AT TIME ZONE` puede
usarse en persistencia, pero no conserva el nombre IANA original).

Alcance de hoy: **etapa Reference** con fixtures mínimos sintéticos y un ejemplo sellado no
productivo. No se descarga ni importa tzdb mundial, no se modifica PREP, no se crean tablas de
transiciones ni motor temporal, no se crea UI nueva.

## Modelo de datos (conceptual)

- **TimeZone:** `timezone_id` (UUID estable, asignado por PREP y persistido; el sistema no lo genera),
  `iana_name` (nombre oficial IANA obligatorio y único sin distinguir mayúsculas), `kind`
  (`geographic` | `fixed_offset`), `status` (`active` | `inactive`). **Sin** offset ni DST permanentes.
- **TimeZoneAlias:** `alias` único, `timezone_id` destino. El destino es directamente el
  `timezone_id` canónico: no hay cadenas ni ciclos.
- **CountryTimeZone:** par único (`country_id`, `timezone_id`) con `source` obligatorio. Una zona
  puede no tener país; un país puede tener varias zonas.
- **TimeZoneLocale:** par único (`timezone_id`, `locale_id`) con `label`, `search_terms` y `source`
  obligatorios. Es opcional: sin localización se usa el nombre IANA como fallback documentado. No se
  atribuyen traducciones a IANA ni se incorpora CLDR; el catálogo opera sin traducciones.
- **TimeZoneSnapshot:** versión del catálogo (`snapshot_version`), digest, versiones de Locale y
  Countries usadas, `tzdb.version`, `tzdb.profile`, hashes de archivos, procedencia, artefacto
  completo e inmutabilidad. La versión del catálogo es distinta de la versión del motor temporal
  del runtime.

## Requisitos funcionales

- RF-1. El catálogo SHALL ser global, sin `tenant_id` ni partición por tenant.
- RF-2. Cada zona SHALL tener `timezone_id` UUID estable e inmutable; el sistema NO SHALL generarlo.
- RF-3. `iana_name` y `alias` SHALL ser únicos sin distinguir mayúsculas y SHALL ser espacios de
  nombres disjuntos.
- RF-4. `kind` SHALL ser `geographic` o `fixed_offset` (inmutable tras publicar) y `status`
  `active` o `inactive`; el catálogo NO SHALL persistir offsets ni indicador DST.
- RF-5. Un snapshot SHALL ser completo: no puede omitir zonas ni alias publicados. Un alias publicado
  NO SHALL cambiar de destino ni de escritura. El nombre IANA puede cambiar de versión solo si el
  nombre anterior queda como alias del mismo `timezone_id`.
- RF-6. La resolución de un alias SHALL ser directa y determinista al `timezone_id` canónico; NO SHALL
  haber cadenas, ciclos ni alias igual al nombre canónico.
- RF-7. `CountryTimeZone` SHALL tener combinación única, FK a Countries y procedencia (`source`)
  no vacía y sin espacios en los bordes; un
  país inexistente SHALL rechazar el snapshot. Una asociación nueva respecto de la vigente con un
  país `inactive` SHALL rechazarlo; una vigente se admite aunque su país haya pasado a `inactive`.
- RF-8. `TimeZoneLocale` SHALL ser opcional, único por par, con `locale_id` existente en Locale (y
  `active` para altas nuevas), `label`, términos y fuente explícita (`source`) no vacíos y sin
  espacios en los bordes. No se exige CLDR ni locales obligatorios.
- RF-9. Cada snapshot SHALL declarar `tzdb.version`, `tzdb.profile`, archivos con `sha256`, procedencia
  por rol (`zones`, `aliases`, y `country_associations`/`localizations` cuando correspondan), conflictos
  resueltos, versiones de dependencias válidas y digest recalculado; se clasifica A/B/C/D.
  `tzdb.profile` SHALL ser `tzdb-iana-v1`: la incorporación y `diff` SHALL rechazar cualquier otro.
- RF-10. La incorporación SHALL ser atómica e idempotente; zonas y alias publicados nunca se borran.
- RF-11. `diff` SHALL mostrar cambios sin escribir, incluidos los de los metadatos publicados en
  `/version`: tzdb, procedencia y versiones vigentes de Locale y Countries.
- RF-12. La publicación SHALL distinguir versión del catálogo (`snapshot_version`) de versión tzdb
  (`tzdb.version`) y del motor temporal; la compatibilidad se calcula contra el runtime (`engine`,
  `runtime.tzdb_version`, `compatible`, `unavailable_zones`).
- RF-13. El catálogo NO SHALL depender de divisiones administrativas ni deducir límites geográficos
  desde coordenadas representativas.
- RF-14. La búsqueda por texto SHALL aceptar `q`, `country_id` opcional, `locale_id` opcional,
  `include_inactive`, `limit` y `offset`; SHALL tolerar mayúsculas y acentos conservando la escritura
  oficial, devolver cada zona una sola vez aunque coincida por nombre y alias, ordenar de forma
  determinista por `iana_name` binario (desempate `timezone_id`) y paginar con `total`.
- RF-15. La consulta por `timezone_id` SHALL devolver la zona o error explícito (`invalid_timezone_id`
  422, `timezone_not_found` 404).
- RF-16. La resolución de nombre IANA o alias SHALL distinguir el `identifier` recibido del destino
  resuelto (`match`: `canonical` | `alias`) y SHALL devolver error explícito para desconocidos
  (`identifier_not_found` 404) o mal formados (`invalid_identifier` 422).
- RF-17. Listar zonas por país SHALL validar el `country_id` (`invalid_country_id` 422,
  `country_not_found` 404) y ordenar por `iana_name`.
- RF-18. La API SHALL exponer metadatos de publicación y compatibilidad con el runtime.
- RF-19. Cuando se pida un `locale_id` sin localización para la zona, la respuesta SHALL usar el nombre
  IANA con `label_fallback=true`, `label_source=null`; un locale inválido/inexistente es 422
  (`invalid_locale_id` / `unknown_locale`).
- RF-20. Todos los contratos SHALL ser de solo lectura (405 en escritura), con sobre
  `{snapshot_version, data|error}`, códigos estables y 503 para falla técnica. Una ruta desconocida
  bajo `/v1/time-zones` (404 `not_found`) y un método no permitido (405 `method_not_allowed`) usan
  el mismo sobre, con `snapshot_version` `null`.
- RF-21. El contrato de autocompletado SHALL documentarse sin UI nueva: un campo Zona horaria, país
  como filtro, detección del navegador solo como sugerencia (nunca inferencia silenciosa con varias
  opciones), sin prometer búsqueda por ciudades arbitrarias y cualquier offset mostrado debe indicar
  el instante para el cual se calculó.
- RF-22. Los fixtures del motor temporal SHALL cubrir hora repetida, hora inexistente, offset
  fraccionario, cruce de fecha y recurrencia civil frente a duración absoluta, con resultados
  esperados independientes del código probado.
- RF-23. Consumidores de lectura SHALL tener solo `SELECT`; el cargador SHALL tener permisos mínimos;
  `anon`, `authenticated` y `PUBLIC` no acceden al schema `reference`.
- RF-24. Hasta que PREP publique Time Zones (etapa E3), `timezones` SHALL ser opcional en un release
  completo (spec 007). Un `index.json` que no lo declare SHALL aceptarse en `release incorporate` y
  `release diff`: se avisa que se omite, no se ejecuta su CLI ni se toca su catálogo en la base y el
  resumen lo muestra `OMITIDO`. Declarado, SHALL validarse e incorporarse como los demás (una
  declaración vacía o inválida es un error, no una omisión). Los otros seis catálogos SHALL seguir
  siendo obligatorios y uno fuera del grafo SHALL rechazarse. La opcionalidad SHALL declararse en un
  solo lugar (`OPTIONAL_CATALOGS` en `release/manifest.py`), sin depender de `--graph`. Modifica
  RF-2 y RF-12 de la spec 007 solo para este catálogo.

## Criterios de aceptación

- CA-1. Schema publicado = empaquetado; ejemplo sellado con digest y procedencia sintética.
- CA-2. Migración 0007 reproducible: constraints, unicidad, alias sin colisión, FK a Countries/Locale,
  inmutabilidad, sin offsets/DST, privilegios y `downgrade 0006`/`upgrade head`.
- CA-3. Unicidad de zonas y alias (incluida case-insensitive) y alias que no pueden ser canónicos.
- CA-4. Incorporación válida, no-op idempotente, rechazos atómicos (país/locale inexistente, omisión,
  cambio de destino de alias, digest adulterado, perfil no soportado, asociación nueva con país
  `inactive`).
- CA-5. Actualización v2 conserva `timezone_id`; renombre con alias de respaldo; retiro `inactive`.
- CA-6. Búsqueda tolerante, sin duplicados por alias, filtro por país, paginación determinista y
  fallback IANA documentado.
- CA-7. Resolución canónica/alias explícita, desconocidos 404, IDs/listas de países inválidos 422.
- CA-8. Metadatos de publicación y `unavailable_zones` / `compatible=false` cuando el runtime no
  cubre una zona del catálogo.
- CA-9. Motor temporal: cinco casos de fixture con `zoneinfo` y tzdb del runtime informada.
- CA-10. Recorrido de aceptación local: carga CLI → consulta → búsqueda → selección → resolución de
  alias → FK desde un consumidor de prueba → lector sin escritura; evidencia reproducible.
- CA-11. Ausencia de dependencias inversas (arquitectura, imports, triggers y FKs); grafo actualizado.
- CA-12. `ruff format --check`, `ruff check`, `mypy` strict y `sdd validate 010-time-zones` en verde.
- CA-13. Con el grafo real: un release sin `timezones` incorpora y previsualiza los otros seis (exit
  0, aviso y `OMITIDO`); con `timezones` lo incorpora; sin un obligatorio o con un catálogo
  desconocido sale con 2 sin escribir; un release posterior que lo agrega da `NO-OP` en lo anterior
  e incorpora Time Zones. Pruebas unitarias y de integración.

- CA-14. Excepciones de alias (D-1): un snapshot que omite un nombre pendiente se admite; una
  versión posterior puede agregarlo, como alias o como zona; `provenance.alias_exceptions` no invalida
  el documento; un alias publicado sigue sin poder cambiar ni desaparecer. Pruebas unitarias y de
  contrato.

## Decisiones de diseño

- D-1. Fuentes/perfil tzdb (`tzdb-iana-v1`): zonas canónicas = unión de entradas `Zone` de las
  regiones tzdb (incluida `etcetera` para `Etc/GMT±N` y `Etc/UTC`) y de los nombres de `zone.tab` y
  `zone1970.tab`. Un nombre que figura en esas tablas es zona canónica propia, con su `timezone_id` y
  su asociación de país, aunque tzdb lo defina además como enlace (p. ej. `Europe/Oslo`,
  `Europe/Stockholm`, `Europe/Copenhagen`, `Europe/Amsterdam`). Solo son alias los enlaces `Link`
  (de `backward` y de las regiones) cuyo nombre no está en esas tablas; las cadenas se resuelven
  hasta el primer nombre canónico según esta regla, detectando ciclos. Asociaciones país-zona =
  `zone1970.tab` (preferente si hay duplicados idénticos) y `zone.tab` como complemento, registrando
  el archivo en `source`; `kind=fixed_offset` para `Etc/*` y alias a ellos, `geographic` para el
  resto. `zone1970.tab` por sí solo **no** es la lista completa de zonas/alias.
  *Decisión humana (responsable, comunicada por el coordinador), tras la revisión independiente.*
  **Excepciones de alias del perfil** (lista cerrada en `entrega-prep.md`, «Excepciones de alias»):
  se aplican después de la regla anterior. Cuatro alias toman como destino la zona propia del lugar en
  vez del destino de su línea `Link`, y siete nombres quedan **pendientes**: el catálogo no los
  publica. Cambiar la lista requiere decisión humana y un cambio de esta spec. Un nombre pendiente
  puede publicarse en una versión posterior; un alias ya publicado no cambia (RF-5).
  *Propuesta pendiente de la aprobación final del responsable; integrar este texto no autoriza a
  publicar el catálogo.*
- D-2. Sin CLDR ni `TimeZoneLocale` obligatorio en v1; las localizaciones son aditivas y con fuente
  propia. Se descarta exigir traducciones o inferirlas.
- D-3. `kind` inmutable; `iana_name` renombrable solo con alias del nombre anterior apuntando al mismo
  `timezone_id`; destino de alias inmutable (cambio de destino requiere decisión futura/versión mayor).
- D-4. Relaciones país-zona y localizaciones se reemplazan por snapshot (el cargador tiene DELETE
  acotado sobre ellas); zonas, alias y snapshots son inmutables/no borrables.
- D-5. Motor temporal: se reutiliza `zoneinfo` de Python (ya disponible en el runtime) como referencia
  de compatibilidad; no se implementan conversiones, transiciones ni offsets en Reference. La
  integración de PostgreSQL `AT TIME ZONE`/`timestamptz` queda como contrato de consumidor.
- D-6. AUTOCOMPLETADO: un campo `q` + filtro país; detección del navegador (IANA del runtime del
  navegador) es solo sugerencia a validar contra el catálogo; no se infiere si hay varias zonas.
- D-7. Numeración: se reserva `010-time-zones` (001-009 ocupadas/colisión con divisiones
  administrativas 009); no existe mecanismo de reserva transaccional, por lo que el número se valida
  contra `specs/` y `docs/dependency-graph.json` en la rama aislada. Con 009 mergeada en `develop`
  (`0006_subdivisions`), la migración de Time Zones se renumera a `0007` (`down_revision = 0006`).
  *Decisión humana (responsable, comunicada por el coordinador) al autorizar la integración.*

- D-8. Reference hace cumplir en la incorporación y en `diff` el perfil `tzdb-iana-v1` (RF-9; también
  fijado en el schema) y rechaza asociaciones país-zona nuevas con país `inactive` (RF-7), de forma
  atómica. La derivación de zonas y alias de D-1 es responsabilidad de PREP: Reference no recibe las
  tablas tzdb y no puede verificarla.
  *Decisión humana (responsable, comunicada por el coordinador), tras la revisión independiente.*
- D-9. `timezones` es opcional en un release hasta que PREP lo publique (E3), y solo él (RF-24). Sin
  esta excepción, agregar el módulo al grafo exigía a todo release un catálogo que PREP todavía no
  publica.
  *Decisión humana (responsable, comunicada por el coordinador), tras la revisión independiente.*

## Compatibilidad del contrato del release

Afecta el contrato entre PREP (`catalogs/index.json`) y `release incorporate|diff` (spec 007).

- **Release sin `timezones`** (los publicados hasta E3): se procesa como antes de 010, con los
  mismos códigos de salida; se agregan un aviso en `stderr` y la línea `OMITIDO` del resumen. No
  requiere la migración 0007 ni modifica datos de Time Zones ya incorporados.
- **Release con `timezones`:** requiere la migración 0007 y un `reference` que incluya 010. Una
  versión anterior lo rechaza como catálogo desconocido (salida 2, sin escribir), así que PREP no
  debe publicarlo hasta que 010 esté desplegada donde se cargue.
- **Migración de datos:** ninguna.
- **Fin de la transición:** cuando PREP publique Time Zones (E3), quitarlo de `OPTIONAL_CATALOGS`
  con sus pruebas y documentación. Desde entonces un release sin `timezones` se rechaza; es un
  cambio de contrato y requiere decisión humana explícita.
- **Fuera de esta excepción:** `subdivisions` (009) es obligatorio. Un release que no lo declare,
  como v1.0.0, se rechaza con o sin 010.

## Casos límite y no-objetivos

- Zona sin país (`Etc/UTC`, `Etc/GMT+3`, `Antarctica/Troll` en fixtures): válida.
- País con varias zonas (`US`, `CA` en fixtures): lista determinista; nunca se infiere una.
- Alias que coincide con canónico o alias duplicado: rechazo.
- Localización con locale `inactive` para par nuevo: rechazo; un par publicado se conserva.
- Asociación país-zona nueva con país `inactive`: rechazo; una vigente se conserva.
- `tzdb.profile` distinto de `tzdb-iana-v1`: rechazo.
- Zona del catálogo ausente en el runtime: no rompe la API; se informa en metadatos.
- No es objetivo: catálogo mundial cargado, offsets/DST persistidos, transiciones, búsqueda por
  ciudades, UI nueva, implementación de Agendas/Pagos/Vigencia ni integración real con PREP.

## Verificación

Suites `tests/unit/timezones`, `tests/integration/timezones`, `tests/contract/timezones`,
`tests/acceptance/test_time_zones_acceptance.py`, `tools/acceptance/time_zones_acceptance.py`,
contratos de arquitectura/fronteras, 006/007 actualizados al grafo de siete módulos, `ruff`, `mypy`,
`sdd validate 010-time-zones`, `hitl --base develop` y revisión independiente acotada al diff.
