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
  `2025b`); `profile` debe ser `tzdb-iana-v1`; cada archivo usado declara su `sha256`.
- `provenance`: `{sources:[{role,name,edition,retrieved_at,location,checksum,license}],
  unresolved_conflicts:[]}` con roles obligatorios `zones`, `aliases`, y `country_associations` /
  `localizations` si el snapshot incluye esas filas; ningún conflicto sin resolver.
- `timezones`: todas las zonas (no delta), cada una con `timezone_id` UUID estable asignado por
  PREP, `iana_name` oficial, `kind` (`geographic` | `fixed_offset`), `status` (`active` | `inactive`).
- `aliases`: todos los alias (`alias`, `timezone_id` destino directo canónico). Sin cadenas/ciclos,
  sin colisión con nombres canónicos, sin alias nuevos para nombres canónicos publicados.
- `country_timezones`: asociaciones (`country_id` real de Countries, `timezone_id`, `source`).
- `localizations`: opcional; `{timezone_id, locale_id real de Locale, label, search_terms[], source}`.
  Sin CLDR obligatorio; no atribuir traducciones a IANA.

## Fuentes y perfil `tzdb-iana-v1`

1. Descargar la release tzdb oficial de IANA y verificar firmas/checksums; registrar `version`,
   URL/fecha de obtención, licencia (`public domain`/equivalente de IANA) y `sha256` de cada archivo
   incluido en `tzdb.files`.
2. **Zonas:** unión de entradas `Zone` de `africa`, `antarctica`, `asia`, `australasia`, `europe`,
   `northamerica`, `southamerica`, `etcetera`, más las referidas por `zone.tab` y `zone1970.tab`.
   `zone1970.tab` **no** contiene todas las zonas (p. ej. `Etc/*`, zonas sin país) ni los alias.
   `kind=fixed_offset` para `Etc/*` y alias cuyo canónico sea `fixed_offset`; resto `geographic`.
3. **Alias:** `Link` de `backward` (y enlaces de región si aplica), resolviendo cadenas hasta el
   objetivo final con detección de ciclos; registrar el archivo de procedencia a nivel de snapshot.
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
   altas, `search_terms` sin vacíos ni repetidos, provenance completa y `unresolved_conflicts=[]`.

## Compatibilidad y motor temporal

- La versión tzdb del catálogo (`tzdb.version`) es independiente de la versión tzdb del runtime
  (`runtime.tzdb_version` en `/v1/time-zones/version`). PREP documenta la versión usada; la API
  informa `compatible` y `unavailable_zones` contra el motor `python-zoneinfo` del despliegue.
- No incluir offsets, DST, transiciones ni límites geográficos en el snapshot.
- Si en el futuro se requiere retirar una zona o cambiar un destino de alias, requiere análisis de
  compatibilidad y decisión humana explícita (contrato público).
