# Brief funcional — 009 Administrative Subdivisions (REFE-08)

## Necesidad

Necesitamos un catálogo global de provincias, estados y equivalentes administrativos
principales basado en ISO 3166-2 para autocompletado, selección rápida y carga simple.
El catálogo es propiedad exclusiva de `gi-common-reference`, no tiene `tenant_id` y no
expone CRUD público: se actualiza solo por snapshots versionados preparados por PREP.

## Alcance de esta etapa (REFERENCE)

- Catálogo global `subdivisions` con identidad estable `subdivision_id`, código ISO 3166-2
  completo, país (`country_id`), categoría administrativa, estado y vigencia.
- Nombres por `locale_id` (`SubdivisionLocale`), con fallback de lectura explícito para
  mostrar el idioma efectivo cuando falte la traducción pedida.
- Alias verificados para búsqueda, asociados a la misma identidad (no crean identidades).
- Cobertura por país y versión (`pending`, `complete`, `not_applicable`) con justificación.
- Perfil de selección versionado por país: categorías incluidas y excluidas. No se importa
  todo ISO 3166-2 indiscriminadamente. Departamentos, municipios, localidades y niveles
  inferiores quedan excluidos en esta versión; si una exclusión deja a un país sin
  subdivisiones elegibles, la cobertura lo declara `not_applicable` con justificación.
- Contratos públicos de consulta read-only `/v1/subdivisions*` y contrato de snapshot para
  PREP (`subdivision-snapshot.v1`).
- Dependencias directas: `locales` y `countries`. Regiones/Subregiones solo transitiva por
  `countries`. Sin ciclos ni dependencias inversas.
- Aceptación con fixtures sintéticos identificados. **No equivale a cobertura mundial ni a
  aceptación de producción.**

## Fuera de alcance

- Obtención del catálogo mundial, importación real y etapa PREP.
- Departamentos, municipios, localidades y cualquier jerarquía interna de subdivisiones.
- Regiones administrativas nacionales como si fueran Regions/Subregions UN M49.
- CRUD administrativo, cambios por tenant, datos de zonas horarias y evolución de AI-NATIVE.
- UI/Design System nuevos: si no hay consumidor reutilizable adecuado, la aceptación visual
  queda pendiente y se verifica el comportamiento con un consumidor de prueba.

## Decisiones funcionales clave

- Nombre conceptual: Administrative Subdivisions; recurso público: `subdivisions`.
- Se almacena `subdivision_id` en consumidores; el código ISO es clave de resolución, no
  identidad. Un renombre conserva identidad; un cambio territorial declara continuidad
  (`successor_subdivision_ids`) o una nueva identidad.
- Los retirados (`status = inactive`) siguen consultables por id y por su código vigente;
  quedan excluidos por defecto de listados y sugerencias activas. Nunca se borran físicamente.
- Búsqueda por nombre, código y alias sin distinguir mayúsculas ni acentos; se conserva la
  escritura original para mostrar.
- Orden de relevancia: código exacto, nombre exacto, alias exacto, prefijo, contiene;
  desempate estable determinista. Búsqueda mundial incluye `country_id` y `country_alpha2`.
- Estados diferenciados: sin coincidencias, cobertura pendiente y país sin subdivisiones
  aplicables; el texto escrito por el usuario no crea datos globales.
