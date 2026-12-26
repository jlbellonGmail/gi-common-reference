# Contrato de entrega a PREP — Time Zones snapshot v1 (E3)

Este documento define lo que PREP deberá producir en E3. En E2 solo existe un ejemplo sintético
sellado (`contracts/time-zones-snapshot.v1.example.json`), no un paquete mundial.

## Formato

JSON UTF-8, sin claves duplicadas ni números flotantes, validado contra
`contracts/time-zones-snapshot.v1.schema.json` (copia empaquetada idéntica en
`src/gi_common_reference/timezones/infrastructure/time-zones-snapshot.v1.schema.json`).

Campos raíz obligatorios:

- `snapshot_version`: entero positivo del catálogo Time Zones (independiente de tzdb y de otros catálogos).
- `content_digest`: `sha256:` del JSON canónico sin `content_digest` (misma regla y vectores que
  `contracts/locale-snapshot.v1.vectors.json`).
- `locale_snapshot_version`, `country_snapshot_version`: versiones incorporadas y no posteriores a la
  vigente al construir/incorporar.
- `tzdb`: `{version, profile, files:[{name, sha256}]}`. `version` es la versión oficial IANA (p. ej.
  `2025b`); `profile` debe ser `tzdb-iana-v1` (Reference rechaza cualquier otro); cada archivo usado
  declara su `sha256`.
- `provenance`: `{sources:[{role,name,edition,retrieved_at,location,checksum,license}],
  unresolved_conflicts:[]}` con roles obligatorios `zones`, `aliases`, y `country_associations` /
  `localizations` si el snapshot incluye esas filas; ningún conflicto sin resolver.
- `timezones`: todas las zonas (no delta), cada una con `timezone_id` UUID estable asignado por
  PREP, `iana_name` oficial, `kind` (`geographic` | `fixed_offset`), `status` (`active` | `inactive`).
- `aliases`: todos los alias del perfil, tras las excepciones (`alias`, `timezone_id`
  destino directo canónico). Sin cadenas/ciclos,
  sin colisión con nombres canónicos, sin alias nuevos para nombres canónicos publicados.
- `country_timezones`: asociaciones (`country_id` real de Countries, `timezone_id`, `source` sin
  espacios en los bordes).
- `localizations`: opcional; `{timezone_id, locale_id real de Locale, label, search_terms[], source}`;
  `label`, términos y `source` sin espacios en los bordes.
  Sin CLDR obligatorio; no atribuir traducciones a IANA.

## Fuentes y perfil `tzdb-iana-v1`

1. Descargar la release tzdb oficial de IANA y verificar firmas/checksums; registrar `version`,
   URL/fecha de obtención, licencia (`public domain`/equivalente de IANA) y `sha256` de cada archivo
   incluido en `tzdb.files`.
2. **Zonas:** unión de entradas `Zone` de `africa`, `antarctica`, `asia`, `australasia`, `europe`,
   `northamerica`, `southamerica`, `etcetera` y de los nombres de `zone.tab` y `zone1970.tab`. Un
   nombre que figura en esas tablas es zona canónica propia, con su `timezone_id` y su asociación de
   país, aunque tzdb lo defina además como `Link` (p. ej. `Europe/Oslo`, `Europe/Stockholm`,
   `Europe/Copenhagen`, `Europe/Amsterdam`). `zone1970.tab` **no** contiene todas las zonas (p. ej.
   `Etc/*`, zonas sin país) ni los alias. `kind=fixed_offset` para `Etc/*` y alias cuyo canónico sea
   `fixed_offset`; resto `geographic`.
3. **Alias:** solo los `Link` (de `backward` y de las regiones) cuyo nombre **no** está en `zone.tab`
   ni en `zone1970.tab`. Las cadenas se resuelven hasta el primer nombre canónico según el punto 2,
   con detección de ciclos; registrar el archivo de procedencia a nivel de snapshot. Cuenta el destino
   de la línea `Link`, no lo que digan sus comentarios, salvo las excepciones de alias.
4. **Países:** `zone1970.tab` como fuente preferente; `zone.tab` complementa las zonas/países no
   presentes. Registrar en `source` el archivo (y observación de reconciliación si dos fuentes
   coinciden). No inferir asociaciones por coordenadas ni límites geográficos.
5. **Reconciliación entre versiones:**
   - Mantener `timezone_id` por zona canónica entre versiones; no reutilizar IDs.
   - Un renombre de nombre canónico debe conservar el nombre anterior como `alias` apuntando al mismo
     `timezone_id`; si no, el snapshot será rechazado (RF-5).
   - Un alias publicado no puede desaparecer, cambiar de escritura ni cambiar de destino (RF-5);
     si tzdb redirige un alias a otra zona, PREP deberá detener la generación y escalar la decisión
     (cambio incompatible, requiere política futura), no retargetear silenciosamente.
   - Una zona que deja de existir se conserva con `status=inactive`; no se omite.
   - Asociaciones país-zona y localizaciones se pueden agregar/quitar respecto del snapshot vigente;
     el snapshot debe ser completo del estado deseado.
6. **Validaciones previas de PREP:** schema, digest, unicidad case-insensitive de zonas/alias,
   alias != canónicos, todas las referencias a `country_id`/`locale_id` existentes y activos para
   altas (Reference rechaza una asociación país-zona o localización nueva con país o locale
   `inactive`), `search_terms` sin vacíos ni repetidos, provenance completa y `unresolved_conflicts=[]`.

### Excepciones de alias

*Propuesta pendiente de la aprobación final del responsable.*

Lista cerrada. «Destino de la fuente» es el que da la línea `Link` en la edición revisada (2026f).

| Alias | Destino de la fuente | Destino publicado |
|---|---|---|
| `Africa/Asmera` | `Africa/Nairobi` | `Africa/Asmara` |
| `America/Coral_Harbour` | `America/Panama` | `America/Atikokan` |
| `Pacific/Ponape` | `Pacific/Guadalcanal` | `Pacific/Pohnpei` |
| `Pacific/Truk` | `Pacific/Port_Moresby` | `Pacific/Chuuk` |

Nombres pendientes, que no se publican ni como zona ni como alias: `Africa/Timbuktu`,
`America/Rainy_River`, `America/Virgin`, `Antarctica/South_Pole`, `Atlantic/Jan_Mayen`, `Iceland`,
`Pacific/Yap`. Resolverlos devuelve `identifier_not_found` (404). Las zonas propias de esos lugares
sí se publican. Destino de cada pendiente en la fuente (tzdata 2026f, `backward`):

| Pendiente | Destino de la fuente |
|---|---|
| `Africa/Timbuktu` | `Africa/Abidjan` |
| `America/Rainy_River` | `America/Winnipeg` |
| `America/Virgin` | `America/Puerto_Rico` |
| `Antarctica/South_Pole` | `Pacific/Auckland` |
| `Atlantic/Jan_Mayen` | `Europe/Berlin` |
| `Iceland` | `Africa/Abidjan` |
| `Pacific/Yap` | `Pacific/Port_Moresby` |

`America/Rainy_River` queda pendiente porque tzdata 2026f advierte que el noroeste de
Ontario podría requerir cambios, y un alias publicado no puede volver a ser zona.

PREP falla cerrado si, para un nombre de la lista, la fuente cambia el destino de su línea `Link`,
lo convierte en zona o lo retira, o si el destino publicado deja de ser canónico. PREP registra las
excepciones aplicadas en `provenance.alias_exceptions`
(`{retargeted:[{alias, source_target, published_target}], withheld:[{alias, source_target}]}`).

### Abreviaturas sin horario de verano

`EST` resuelve a `America/Panama` y `MST` a `America/Phoenix`, que no aplican horario de verano. No
equivalen a `America/New_York` ni a `America/Denver`, que sí lo aplican. Un consumidor no debe
presentarlas como «hora del este» u «hora de montaña» de Estados Unidos.

### Observaciones sobre la regla de nombres

Los puntos 2 y 3 son decisión humana (spec D-1). Las cifras de este apartado son anteriores a las
excepciones de alias. Aplicados a los datos compilados del paquete
`tzdata` 2026.5 (IANA 2026e; `tzdata.zi`, `zone.tab`, `zone1970.tab`): 344 entradas `Zone` (sin
`Factory`) más 106 nombres de las tablas que además son `Link` dan 450 canónicos y 147 alias, sin
solapamiento, sin ciclos y sin cadenas de `Link`. Con esos datos:

- La unión de ambas tablas asocia a `NO`, `SE`, `DK` o `IS` dos zonas (la propia, de `zone.tab`, y la
  compartida, de `zone1970.tab`).

### Condición para E3: decisión humana sobre alias irreversibles

**Antes de publicar datos mundiales** una persona debe aprobar la lista de excepciones de alias y el
resto de los destinos de la edición: el destino de un alias publicado es inmutable. PREP no debe
publicar el paquete mundial sin esa aprobación registrada.

## Publicación en un release completo

El release (`catalogs/index.json`, spec 007) declara Time Zones con la clave `timezones` y la misma
forma que los demás catálogos (`version`, `file` bajo `catalogs/`, `sha256`, `content_digest`).

- **Hasta E3:** `timezones` es opcional (spec RF-24). `release incorporate` y `release diff`
  aceptan un release sin él, avisan que se omite y siguen con los otros seis, que son obligatorios
  (incluido `subdivisions`).
- **Primera publicación:** agregar la clave solo cuando la base de destino tenga la migración 0007 y
  el código de `reference` incluya 010; una versión anterior la rechaza como catálogo desconocido.
  Una vez declarado, se valida e incorpora como cualquiera: un rechazo detiene el release.
- **Después:** Reference quitará la opcionalidad con una decisión explícita; desde entonces todo
  release debe declarar `timezones`.

## Compatibilidad y motor temporal

- La versión tzdb del catálogo (`tzdb.version`) es independiente de la versión tzdb del runtime
  (`runtime.tzdb_version` en `/v1/time-zones/version`). PREP documenta la versión usada; la API
  informa `compatible` y `unavailable_zones` contra el motor `python-zoneinfo` del despliegue.
- No incluir offsets, DST, transiciones ni límites geográficos en el snapshot.
- Si en el futuro se requiere retirar una zona o cambiar un destino de alias, requiere análisis de
  compatibilidad y decisión humana explícita (contrato público).
