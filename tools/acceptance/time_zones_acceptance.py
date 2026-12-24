"""Runner de aceptación local de Time Zones (010, etapa Reference).

Ejecuta `tests/acceptance/test_time_zones_acceptance.py` y deja la evidencia reproducible en
`acceptance/time-zones/evidence/`. No inventa resultados: copia lo ejecutado y calcula sha256.
"""

import argparse
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "acceptance" / "time-zones" / "evidence"
GENERATED = (
    "01-environment.txt",
    "02-inputs-sha256.json",
    "03-commands.json",
    "04-http-transcripts.json",
    "05-acceptance-results.txt",
    "06-manifest-sha256.txt",
)


def run(*argv: str) -> str:
    try:
        done = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, check=False)
    except OSError as error:
        return f"no disponible ({type(error).__name__})"
    return (done.stdout + done.stderr).strip()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def scrub_paths(text: str) -> str:
    """Quita de la evidencia las rutas del repo, el venv, los temporales y el usuario."""
    for path, label in (
        (str(ROOT), "<repo>"),
        (sys.executable, "<venv>/python.exe"),
        (sys.prefix, "<venv>"),
        (tempfile.gettempdir(), "<tmp>"),
        (str(Path.home()), "<home>"),
    ):
        # Admite `\`, `\\` (ruta escapada en JSON) y `/` como separador.
        parts = re.split(r"[\\/]+", path.rstrip("\\/"))
        pattern = r"(?:\\{1,2}|/)".join(re.escape(part) for part in parts) + r"(?![\w.-])"
        text = re.sub(pattern, label, text, flags=re.IGNORECASE)
    return re.sub(r"pytest-of-[^\\/\s\"]+", "pytest-of-<user>", text)


def normalize(text: str) -> str:
    text = re.sub(r" in \d+(\.\d+)?s( \(\d+:\d+:\d+\))?", "", text)
    text = re.sub(r"(?:\S*[\\/])?\.venv[\\/]Scripts[\\/]python\.exe", "<venv>/python.exe", text)
    text = re.sub(
        r"(?:\S*[\\/])?\.venv[\\/]([^\s]+)",
        lambda match: "<venv>/" + match.group(1).replace("\\", "/"),
        text,
    )
    return scrub_paths(text).strip()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="origin/develop")
    args = parser.parse_args()
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    for name in GENERATED:
        (EVIDENCE / name).unlink(missing_ok=True)
    env = {**os.environ, "PYTHONUTF8": "1", "ACCEPTANCE_EVIDENCE_DIR": str(EVIDENCE)}
    env["PYTHONPATH"] = str(ROOT / "src")
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "tests/acceptance/test_time_zones_acceptance.py",
            "-v",
            "-p",
            "no:cacheprovider",
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    (EVIDENCE / "05-acceptance-results.txt").write_text(
        normalize(result.stdout + result.stderr) + "\n", encoding="utf-8", newline="\n"
    )
    versions = run(sys.executable, "-m", "pip", "list", "--format=freeze")
    wanted = (
        "fastapi",
        "psycopg",
        "pydantic",
        "pytest",
        "alembic",
        "uvicorn",
        "testcontainers",
        "tzdata",
    )
    pinned = [line for line in versions.splitlines() if line.split("==")[0].lower() in wanted]
    status = run(
        "git",
        "status",
        "--porcelain",
        "--",
        ".",
        ":(exclude)acceptance/time-zones/evidence",
    ).replace("\n", "; ")
    (EVIDENCE / "01-environment.txt").write_text(
        "\n".join(
            [
                "# Aceptación local Time Zones (sintético, no productivo)",
                f"python: {platform.python_version()} ({platform.system()})",
                f"git HEAD: {run('git', 'rev-parse', 'HEAD')}",
                f"worktree: {ROOT}",
                f"git base ({args.base}): {run('git', 'rev-parse', args.base)}",
                f"git status (sin evidencia generada): {status or '(limpio)'}",
                "ai-native: " + run("node", ".ai-native/ai-native.mjs", "version").splitlines()[0],
                "base de datos: postgres:16-alpine (testcontainers, descartable)",
                "paquetes:",
                *(f"  {line}" for line in sorted(pinned)),
                f"pytest exit code: {result.returncode}",
            ]
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    for source, target in (
        ("inputs-sha256.json", "02-inputs-sha256.json"),
        ("commands.json", "03-commands.json"),
        ("http-transcripts.json", "04-http-transcripts.json"),
    ):
        (EVIDENCE / source).replace(EVIDENCE / target)
        scrubbed = scrub_paths((EVIDENCE / target).read_text("utf-8"))
        json.loads(scrubbed)
        (EVIDENCE / target).write_text(scrubbed, encoding="utf-8", newline="\n")
    files = sorted(p for p in EVIDENCE.iterdir() if p.is_file() and p.name in GENERATED[:5])
    manifest = "\n".join(f"{sha256(p)}  {p.name}" for p in files)
    (EVIDENCE / "06-manifest-sha256.txt").write_text(
        manifest + "\n", encoding="utf-8", newline="\n"
    )
    print(manifest)
    print(f"pytest exit code: {result.returncode}")
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
