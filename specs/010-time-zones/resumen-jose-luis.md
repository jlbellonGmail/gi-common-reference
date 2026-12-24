# Resumen para José Luis — Time Zones (REFE-08, etapa Reference)

- **Qué quedó:** módulo `timezones` completo en Reference (snapshot v1, migración 0006, dominio,
  incorporación/diff, API de solo lectura `/v1/time-zones*`, grafo actualizado con dependencias
  `locales` + `countries`), con fixtures sintéticos y ejemplo sellado no productivo.
- **Contratos clave:** identidad estable `timezone_id` separada del nombre IANA; alias sin cadenas y
  con destino inmutable; países como relación N:M (una zona puede no tener país); localizaciones
  opcionales con fallback al nombre IANA (sin CLDR obligatorio); versión de catálogo separada de
  versión tzdb y del motor temporal; búsqueda tolerante a mayúsculas/acentos, sin duplicar alias,
  paginada y determinista; resolución distingue identificador recibido y destino.
- **Lo que NO se hizo (a propósito):** no se descargó/importó el catálogo mundial, no se tocó PREP,
  no se crearon tablas de transiciones ni motor temporal nuevo (se usa `python-zoneinfo` existente),
  no se creó UI ni se implementaron Agendas/Pagos/Vigencia reales (quedan como contratos futuros).
- **Etapas:** E1 PASS, E2 PASS (local), E3 PREP PENDIENTE (contrato `entrega-prep.md` listo), E4
  importación integrada PENDIENTE.
- **Decidido tras la revisión:** los nombres de `zone.tab`/`zone1970.tab` son zonas canónicas aunque
  tzdb los enlace; Reference rechaza perfiles distintos de `tzdb-iana-v1` y asociaciones país-zona
  nuevas con países `inactive`.
- **Decisiones humanas pendientes:** revisión/aprobación del diff y merge; aprobar la política de
  alias inmutable y renombre con alias de respaldo; aprobar el perfil `tzdb-iana-v1` para E3; decidir
  si se incorpora alguna localización en español en el paquete mundial (opcional, no bloqueante).
- **Próximo paso:** PREP implementa el perfil `tzdb-iana-v1` y genera el snapshot mundial versionado;
  después se importa en entorno local/gi-dev y se ejecuta aceptación integrada.
