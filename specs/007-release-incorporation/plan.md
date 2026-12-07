# Plan 007 — Incorporar un release completo de PREP

- **Estado:** approved (2026-12-07, derivado de la spec; mismo alcance)
- **Spec:** [spec.md](spec.md)
- **Perfil:** `python-service`

## Precondición

`feature/007-release-incorporation` parte de `develop` `cd0a82a` (001–006 mergeadas).

## Diseño

| Decisión | Elección | Motivo |
|---|---|---|
| D1 Módulo | Paquete transversal `src/gi_common_reference/release/` (no es un catálogo): `manifest.py` (índice y sha256), `graph.py` (orden), `orchestrator.py` (secuencia, parada, resumen) y `cli.py` (argumentos, entorno, subprocesos) | Operación transversal; no pertenece a ningún catálogo ni agrega datos. |
| D2 Reutilización | Cada snapshot se incorpora ejecutando **la CLI del catálogo** como subproceso (`sys.executable -m <cli> incorporate|diff <archivo>`, módulo tomado del grafo) | Son exactamente las funciones, validaciones, mensajes, transacción y política de salida de `incorporate`; cero duplicación. No importa internos de ningún catálogo: `architecture.json`, la raíz de composición y su allowlist no cambian. |
| D3 Orden | `incorporationOrder` del grafo, validado contra `dependsOn` (cada dependencia antes, sin ciclos, conjunto = módulos); versiones ascendentes por catálogo | RF-4: el orden no vive en el código. |
| D4 Índice | Rutas `catalogs/<…>` resueltas dentro de la carpeta dada (sin `..` ni absolutas); sha256 de todos los archivos antes de la primera CLI; índice y grafo deben declarar los mismos catálogos | RF-2/RF-3. Un sha256 distinto es una entrega corrupta: error operativo (2), no un rechazo de reglas. |
| D5 Resultado de cada paso | Código de salida de la CLI + prefijo de la primera línea de stdout (`INCORPORADO`, `NO-OP`, `DIFF`); cualquier otra combinación → error 2 | Contrato de salida estable y documentado de las CLIs (§4–§11). |
| D6 Capacidades | `diff` en `countries`, `currencies`, `units`; `check-integrity` en `currencies` (constantes del comando, verificadas contra los parsers reales por prueba) | El grafo no declara subcomandos; CA-9 impide que diverjan. |
| D7 `diff` | No se detiene en rechazos; `provisional` si una dependencia (o versión previa del mismo catálogo) no quedó `NO-OP`; solo un rechazo no provisional, un error o la integridad violada cambian el código | `diff` evalúa contra la base actual; en una base vacía todo lo que depende de Locales es orientativo. |
| D8 Salida | Salida de cada CLI retransmitida con prefijo `[catálogo vN]` (stdout→stdout, stderr→stderr); hijos con `PYTHONIOENCODING=utf-8`; la URL y su contraseña se reemplazan por `<REFERENCE_DATABASE_URL>`/`***` si aparecieran; la propia salida del comando usa `backslashreplace` | RF-14 y la misma robustez de codificación que las CLIs. |
| D9 Banderas | Nota cuando la salida de un rechazo contiene `RF-49` y «el asset no existe», con la carpeta `assets` del índice | RF-13 sin acoplar el comando a Countries. |
| D10 Grafo por defecto | `<raíz del repositorio>/docs/dependency-graph.json` (relativo al paquete en una copia `src/`); `--graph` para otra ruta | El comando se ejecuta desde la copia del repositorio, igual que `alembic`. |
| D11 CA-14 de 006 | `test_14` compara el merge-base con la **punta de 006** (`origin/feature/006-cross-module-acceptance` si es ancestro de HEAD) en lugar de HEAD | CA-14 garantiza qué introdujo 006; comparando con HEAD fallaría ante cualquier feature posterior que agregue código (como 007). Cambio mínimo, misma garantía. |

## Archivos

- `src/gi_common_reference/release/{__init__,manifest,graph,orchestrator,cli}.py` (nuevos)
- `tests/unit/release/**` (nuevos), `tests/integration/test_release_incorporation.py` (nuevo)
- `tests/acceptance/test_cross_module_acceptance.py` (solo `test_14`, D11)
- `docs/operacion.md` (sección nueva), `README.md` (referencia)
- `specs/007-release-incorporation/*`

## Verificación

`pytest tests/unit/release tests/integration/test_release_incorporation.py`, contratos de arquitectura y composición, `test_02`/`test_14` de 006, `ruff format --check .`, `ruff check .`, `mypy`, `sdd validate 007-release-incorporation`, y un ensayo manual contra el release real de PREP v1.0.0 en un Postgres descartable.
