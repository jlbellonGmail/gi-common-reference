# Brief integral — Time Zones (REFE-08, etapa Reference)

## 1. Propósito y alcance

Incorporar en `gi-common-reference` un catálogo **global** de zonas horarias IANA (Time Zones) que
sirva a agendas, pagos online y vigencia de servicios. Prioridades REFE-08: carga simple,
autocompletado y composición entre módulos.

Esta ejecución entrega únicamente la **etapa Reference** (E1 diseño/contratos y E2 implementación
local verificable). No descarga ni importa el catálogo mundial, no modifica PREP, no crea UI nueva y
no implementa tablas de transiciones ni un motor temporal propio. El trabajo paralelo de divisiones
administrativas (spec 009/worktree) no se toca.

## 2. Decisiones de diseño

1. **Identidad estable separada del nombre:** `timezone_id` UUID inmutable; el nombre IANA es clave
   oficial de resolución. Un renombre entre versiones se acepta solo conservando el nombre anterior
   como alias del mismo `timezone_id`.
2. **Clasificación:** `geographic` vs `fixed_offset`. **Sin offset ni DST como atributos
   permanentes**; pertenecen al motor temporal y al instante consultado.
3. **Alias:** apuntan directamente al `timezone_id` destino; sin cadenas ni ciclos. El destino de un
   alias publicado es inmutable y los alias nunca se borran (compatibilidad entre publicaciones).
4. **Relación con Countries:** N:M (`country_timezone`) con par único y procedencia (`source`)
   obligatoria. Una zona puede no tener país; un país puede tener muchas zonas. No se deducen
   límites geográficos desde coordenadas representativas ni se depende de divisiones administrativas.
5. **Localizaciones:** `timezone_locale` opcional (etiqueta + términos de búsqueda + fuente), sin
   CLDR obligatorio ni traducciones atribuidas a IANA. Fallback documentado: nombre IANA.
6. **Publicación:** se reutiliza la infraestructura de snapshots y clasificación A/B/C/D de 001.
   Se registran versión del catálogo (`snapshot_version`), versión tzdb (`tzdb.version`), perfil de
   construcción, archivos con `sha256` y procedencia. La versión del motor temporal es distinta y se
   informa en la API de metadatos (`runtime`).
7. **Compatibilidad catálogo/runtime:** cada zona active se contrasta con el motor `python-zoneinfo`;
   se informan `compatible` y `unavailable_zones`. Una zona no disponible en el runtime no se oculta.
8. **Motor temporal:** se identifica `zoneinfo` (stdlib, mantenido, compatible con tzdb) como motor
   existente para conversión/offsets/horas ambiguas; PostgreSQL `timestamptz`/`AT TIME ZONE` es una
   alternativa de persistencia/consulta, pero `timestamptz` no conserva el nombre IANA original.
9. **Contratos de lectura:** búsqueda (`q`, país opcional, locale, paginación), por ID, resolución
   IANA/alias (identificador recibido vs destino), listado por país, metadatos de publicación.
   Solo lectura (405 en escritura), errores estables 404/422/503. Autocompletado verificado por
   contrato HTTP (no se crea UI).

## 3. Fuentes y perfil tzdb para PREP (E3, pendiente)

Fuentes primarias: `https://www.iana.org/time-zones`, `https://data.iana.org/time-zones/theory.html`,
`https://data.iana.org/time-zones/tzdb/zone1970.tab`.

`zone1970.tab` **no** es la lista completa de identificadores ni alias. Perfil propuesto
`tzdb-iana-v1`:

- **Zonas:** unión de entradas `Zone` de los archivos de región tzdb (`africa`, `antarctica`,
  `asia`, `australasia`, `europe`, `northamerica`, `southamerica`, `etcetera`) y de los nombres de
  `zone.tab` y `zone1970.tab`, que son canónicos propios aunque tzdb los defina además como `Link`
  (p. ej. `Europe/Oslo`); `Etc/*` se clasifica `fixed_offset`, el resto `geographic`.
  `zone.tab`/`zone1970.tab` no listan `Etc/*` ni todas las zonas sin país.
- **Alias:** solo los `Link` cuyo nombre no está en esas tablas, con las cadenas resueltas hasta el
  primer nombre canónico y detección de ciclos; nunca se publica un alias que apunte a otro alias.
- **Países:** `zone1970.tab` como fuente preferente y `zone.tab` como complemento; cada asociación
  registra su archivo en `source`.
- La regla de nombres es decisión humana (spec D-1); Reference además exige `tzdb.profile =
  tzdb-iana-v1` (D-8).
- **Localizaciones:** fuera del perfil base; solo si PREP aporta fuente declarada (no CLDR por
  defecto).
- **Integridad:** incluir `version` tzdb oficial (p. ej. `2025b`), `sha256` de cada archivo usado y
  `provenance` por rol. Ver `entrega-prep.md`.

## 4. Responsabilidades y grafo

```text
Locales ─┬─> Countries ──> TimeZones
         └───────────────> TimeZones
TimeZones ──(contratos futuros)──> Agendas / Pagos / Vigencia
Preferencias de zona (tenant/persona/establecimiento) ──> TimeZones
```

- Time Zones depende de Countries y Locales donde sus asociaciones lo requieren; Countries y Locales
  **no** adquieren dependencias inversas.
- Reference posee identidad, alias, relaciones, búsqueda y versiones.
- Motor temporal posee conversión, offsets, horas ambiguas/inexistentes mediante un motor mantenido
  compatible con tzdb (`zoneinfo` / PostgreSQL `AT TIME ZONE`). Reference no construye motor nuevo.
- **Agendas (futuro):** horario local, zona, recurrencia y política ante cambios de reglas.
- **Pagos (futuro):** instantes de operaciones, vencimientos, confirmaciones, reintentos y reglas
  del proveedor.
- **Vigencia (futuro):** inicio, fin, duración contractual, gracia y autorización.
- **Tenant/persona/establecimiento (futuro):** zona preferida u operativa y reglas de precedencia.

Reglas de uso (documentadas como contrato, no implementadas en consumidores):
- Hechos ocurridos: instante UTC.
- Citas futuras y recurrencias: conservar intención local y zona cuando corresponda.
- No equiparar un día civil a 24 horas.
- `timestamptz` no conserva el nombre IANA original.
- Preferir intervalos `[inicio, fin)`, dejando la decisión contractual al módulo.
- Horas ambiguas o inexistentes: informar el caso; política explícita del consumidor.
- No reescribir hechos históricos por actualizar tzdb.

## 5. Experiencia de carga y autocompletado

- Un campo **Zona horaria**; país como filtro opcional.
- Detección del navegador (IANA del runtime del navegador) **solo como sugerencia** validada contra
  el catálogo; nunca inferencia silenciosa si el país tiene varias zonas.
- Buscar por ciudades arbitrarias requiere otro catálogo: **no se promete** cobertura.
- Cualquier offset mostrado debe indicar el instante para el cual se calculó (responsabilidad del
  consumidor/motor temporal).
- El contrato HTTP (`GET /v1/time-zones?q=&country_id=&locale_id=&limit=&offset=`) es la base de
  autocompletado; los alias no duplican entradas en el selector.

## 6. Exclusiones y límites

- No actualizar AI-NATIVE (v4.0.1 detectada, no se asume v4.1.0).
- No implementar Agendas, Pagos ni Vigencia.
- No modificar PREP, ni descargar/importar tzdb mundial.
- No aplicar cambios a Supabase remoto; no push/merge/publicación sin autorización.
- No crear aplicación UI nueva; no tablas de transiciones ni motor temporal.
- Limitación de herramienta: AI-NATIVE v4.0.1 no ofrece Native Acceptance ni Dependency Graph; la
  aceptación es caja negra local y el grafo es artefacto verificado por pruebas, no un comando nuevo.
