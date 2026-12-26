# Roadmap — Time Zones (REFE-08)

- **E1. Diseño y contratos — PASS (esta ejecución).** Brief integral, spec, plan, modelo de datos,
  grafo de dependencias/relaciones, contrato de snapshot v1, OpenAPI v1, contrato de entrega a PREP.
- **E2. Implementación Reference y aceptación local — PASS (esta ejecución).** Migración 0007,
  módulo `timezones`, CLI `incorporate|diff`, API de solo lectura, fixtures sintéticos mínimos,
  pruebas unitarias/integración/contrato/aceptación local con evidencia reproducible. Sin catálogo
  mundial.
- **E3. PREP y paquete mundial versionado — PENDING.** PREP debe implementar el perfil
  `tzdb-iana-v1` (ver `entrega-prep.md`), descargar/verificar tzdb oficial, construir el snapshot
  completo, validar unicidad/resolución de alias y emitir el release con `sha256`/`content_digest`.
  No se modificó PREP ni se descargó tzdb en esta ejecución.
  **Condición:** antes de publicar datos mundiales, aprobación humana de la lista de excepciones de
  alias (`entrega-prep.md`, «Excepciones de alias»; hoy propuesta, sin aprobar) y del resto de los
  destinos de la edición: el destino de un alias publicado es inmutable.
- **E4. Importación y aceptación integrada — PENDING.** Requiere antes resolver el costo por pedido
  de `/version` (`status.md`, «Pendiente obligatorio antes de E4»). Incorporar el paquete mundial en un entorno
  (gi-dev/desa) con revisión humana, verificar volumen/compatibilidad con el motor temporal del
  despliegue y ejecutar aceptación transversal con consumidores reales de Agendas, Pagos y Vigencia.
