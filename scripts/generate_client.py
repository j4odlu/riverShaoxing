"""Windows-compatible wrapper around the official OpenAPI client generator."""

import json
import os
from pathlib import Path
import shutil
import subprocess

root = Path(__file__).resolve().parents[1]
os.environ["FASTAPI_ENV"] = "development"
os.chdir(root / "backend")
from app.main import app  # noqa: E402

(root / "frontend/openapi.json").write_text(
    json.dumps(app.openapi(), ensure_ascii=False), encoding="utf-8"
)
bun = shutil.which("bun.cmd") or shutil.which("bun")
if not bun:
    raise SystemExit("Bun is required for the existing client generator")
subprocess.run([bun, "run", "generate-client"], cwd=root / "frontend", check=True)
# Normalize formatting deterministically in the generation pipeline; never hand-edit SDK logic.
for generated in (root / "frontend/src/client").rglob("*.ts"):
    generated.write_text(
        "\n".join(
            line.rstrip() for line in generated.read_text(encoding="utf-8").splitlines()
        )
        + "\n",
        encoding="utf-8",
    )
