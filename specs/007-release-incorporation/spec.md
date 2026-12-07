# 007-release-incorporation — Incorporar un release completo de PREP en un solo comando

- **Estado:** aprobada para implementación autónoma (encargo del responsable, 2026-12-07: «que incorporar los catálogos en un entorno sea importar, verificar y listo»; se mantienen los `incorporate` individuales y se agrega uno que incorpora el release completo); merge = decisión humana.
- **Tipo:** Feature de operación (comando nuevo). **No cambia** reglas, validaciones, contratos públicos, migraciones ni la identidad persistida de ningún catálogo.
- **Depende de:** `001-locales`, `002-regions-subregions`, `003-countries`, `004-currency`, `005-units-of-measure` (sus CLIs, sin modificarlas) y `006-cross-module-acceptance` (`docs/dependency-graph.json`).
- **Nivel SDD:** normal.

## Contexto y objetivo

PREP (`gi-common-reference-prep`) publica releases versionados (v1.0.0: Locales v2, Regions v1, Countries v1 con 249 banderas SVG, Currencies v1, Units v1) en una carpeta `catalogs/` con un `index.json` que declara, por catálogo y versión, la ruta del snapshot, su `sha256` y su `content_digest`. Hoy el operador debe ejecutar a mano cinco `incorporate` (docs/operacion.md §4–§11) en el orden correcto y luego `check-integrity`.

007 agrega **un comando de operación** que, dado el `catalogs/` de un release, verifica los archivos, incorpora los cinco catálogos en el orden del grafo de dependencias **invocando las mismas CLIs de cada catálogo**, se detiene en el primer rechazo, es idempotente, ofrece un modo de prueba sin escrituras y termina con `check-integrity` y un resumen por catálogo. Las CLIs individuales siguen siendo el camino para cambios de un solo catálogo.

## Usuarios

- **Operador del entorno (p. ej. `gi-dev`):** incorpora un release sin conocer el orden ni los detalles de cada catálogo.
- **Mantenedor:** copia snapshots y banderas al repositorio (tarea aparte, fuera de alcance) y revisa la evidencia.

## Requisitos (EARS)

- RF-1. El sistema SHALL ofrecer `python -m gi_common_reference.release.cli incorporate <catalogs>` y `python -m gi_common_reference.release.cli diff <catalogs>`, donde `<catalogs>` es la carpeta `catalogs/` de un release de PREP con su `index.json`.
- RF-2. El sistema SHALL leer `index.json` y exigir que declare exactamente los catálogos del grafo de dependencias, cada uno con al menos una versión con `version`, `file` (ruta relativa que empieza por `catalogs/`, sin `..`) y `sha256` (`sha256:` + 64 hex).
- RF-3. Antes de cualquier acceso a la base, el sistema SHALL calcular el sha256 de cada snapshot declarado y compararlo con `index.json`; IF alguno no coincide, falta o el índice es inválido, THEN SHALL salir con código 2, listar cada problema y no invocar ninguna CLI de catálogo.
- RF-4. El sistema SHALL determinar el orden de incorporación desde `docs/dependency-graph.json` (`incorporationOrder`, validado contra `dependsOn`: cada dependencia antes que su dependiente, sin ciclos ni módulos desconocidos), no desde un orden fijo en el código; dentro de un catálogo, las versiones del índice se procesan en orden ascendente. IF el grafo es inválido o no se encuentra, THEN SHALL salir con código 2.
- RF-5. Para cada snapshot, el sistema SHALL ejecutar la CLI de su catálogo declarada en el grafo (`python -m <cli> incorporate <archivo>`) como subproceso, sin duplicar reglas ni validaciones, y retransmitir su salida identificando catálogo y versión.
- RF-6. WHEN una CLI de catálogo termina con `RECHAZADO` (código 1), el sistema SHALL detenerse, no ejecutar los catálogos siguientes, mostrar el catálogo, la versión y las violaciones, y salir con código 1. WHEN termina con error operativo (código 2) o con una salida no reconocida, SHALL detenerse y salir con código 2.
- RF-7. El sistema SHALL conservar los códigos de salida del runbook: 0 todo `INCORPORADO`/`NO-OP` e íntegro; 1 `RECHAZADO` o integridad violada; 2 error operativo.
- RF-8. Cada catálogo SHALL seguir siendo atómico por separado; el sistema SHALL NOT prometer una transacción única de los cinco y SHALL dejar documentado que, tras un rechazo, los catálogos anteriores quedan incorporados.
- RF-9. El comando SHALL ser idempotente: re-ejecutarlo con el mismo release da `NO-OP` en lo ya incorporado y continúa con lo pendiente.
- RF-10. `diff` SHALL ejecutar `diff` en cada catálogo que lo ofrece (Countries, Currencies, Units) sin escribir, no detenerse en un rechazo y declarar `SIN DIFF` en los que no lo ofrecen (Locales, Regions). Un resultado `DIFF` o `RECHAZADO` de un catálogo cuya dependencia (o versión anterior del mismo catálogo) no está ya incorporada en este release SHALL marcarse `provisional`, porque `diff` evalúa contra el estado actual de la base.
- RF-11. WHEN termina la incorporación (o el `diff`) sin errores, el sistema SHALL ejecutar `check-integrity` de Currencies y salir con 1 si informa `INTEGRIDAD VIOLADA`.
- RF-12. El sistema SHALL imprimir al final un resumen de una línea por catálogo (versión y resultado: `INCORPORADO`, `NO-OP`, `RECHAZADO`, `ERROR`, `NO EJECUTADO`, `DIFF`, `SIN DIFF`) y una línea de integridad.
- RF-13. El sistema SHALL NOT copiar banderas: siguen siendo package-data de Countries. IF Countries rechaza porque falta un asset de bandera, THEN el sistema SHALL agregar una nota que indique que las banderas son package-data, la carpeta de assets que declara el índice y la sección del runbook.
- RF-14. El sistema SHALL NOT imprimir la URL de conexión ni texto del driver: no imprime variables de entorno, las CLIs de catálogo ya cumplen esa política, y como defensa la URL y su contraseña se reemplazan si aparecieran en la salida retransmitida. IF falta `REFERENCE_DATABASE_URL`, THEN SHALL salir con 2 sin invocar ninguna CLI.
- RF-15. `docs/operacion.md` SHALL incluir la sección «Incorporar un release completo» con el comando en PowerShell y en bash, los códigos de salida, la no-atomicidad conjunta, el modo `diff` y las banderas.

## Criterios de aceptación

- CA-1. Base nueva: `incorporate` incorpora los cinco en el orden del grafo (exit 0), imprime `INTEGRO` y un resumen con cinco `INCORPORADO`; cada catálogo tiene un snapshot. Prueba de integración.
- CA-2. Re-ejecutar el mismo release: cinco `NO-OP`, exit 0, dump de snapshots idéntico. Prueba de integración.
- CA-3. Un Countries rechazado: exit 1, `RECHAZADO` con catálogo y violación; Locales y Regions incorporados; Currencies y Units `NO EJECUTADO` y sin snapshot. Corregido el snapshot (nuevo índice), re-ejecutar da `NO-OP` en Locales/Regions e incorpora el resto (exit 0). Prueba de integración.
- CA-4. Un snapshot alterado (sha256 distinto): exit 2, el problema listado, ninguna tabla de snapshot con filas. Prueba de integración + unitarias del índice.
- CA-5. `diff` sobre base nueva no escribe (dump idéntico), declara `SIN DIFF` en Locales y Regions y marca `provisional` lo que depende de ellos; sobre la base ya incorporada da `NO-OP` sin `provisional`, exit 0. Prueba de integración + unitarias.
- CA-6. El orden sale del grafo: un grafo con otro orden válido cambia el orden de ejecución; un grafo con una dependencia después de su dependiente o un ciclo → exit 2. Pruebas unitarias.
- CA-7. Falta de banderas: Countries con una bandera declarada que el paquete no trae → exit 1 con `RF-49` y la nota de package-data. Prueba de integración.
- CA-8. Ninguna salida contiene la URL ni la contraseña; sin `REFERENCE_DATABASE_URL` → exit 2 sin invocar CLIs. Pruebas de integración y unitarias.
- CA-9. Los catálogos con `diff` declarados en el comando coinciden con los subcomandos reales de cada CLI. Prueba unitaria.
- CA-10. Verificaciones del repositorio en verde (`ruff`, `mypy` strict, pruebas afectadas, `sdd validate 007-release-incorporation`).

## Casos límite y no-objetivos

- **Sin transacción conjunta:** cada catálogo se incorpora en su propia transacción (lo garantiza su CLI). Un corte o rechazo a mitad deja incorporados los anteriores; re-ejecutar es seguro (RF-9).
- **`diff` y dependencias:** Locales y Regions no tienen `diff`; el resultado de un catálogo que depende de cambios aún no incorporados es orientativo (`provisional`) y no cambia el código de salida; la verificación definitiva es la incorporación.
- **`content_digest`:** el comando no lo recalcula; lo verifica la CLI de cada catálogo al incorporar (regla del catálogo). El comando verifica el sha256 de los bytes del archivo.
- **Banderas y copia de snapshots al repositorio:** tarea del mantenedor (docs/entrega-al-oficial.md de PREP §2), fuera de alcance.
- **Grafo:** se lee de `docs/dependency-graph.json` del repositorio (el comando se ejecuta desde una copia del repositorio, como `alembic`); `--graph` permite otra ruta. No se empaqueta en el wheel.
- No se modifican las CLIs, las reglas ni los contratos de 001–005, ni el repositorio de PREP.
