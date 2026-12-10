"""Run destructive template tests ONLY against the isolated river_test database."""

import os
import sys
from pathlib import Path
import subprocess

from dotenv import dotenv_values
from sqlalchemy.engine import make_url


root = Path(__file__).resolve().parents[1]
values = dotenv_values(root / ".env")
url = make_url(values["DATABASE_URL"])
if url.host != "127.0.0.1" or url.port != 55439 or url.database != "river_dev":
    raise SystemExit("Refusing to test outside the project-local development cluster")
env = dict(os.environ, **{k: v for k, v in values.items() if v is not None})
env["DATABASE_URL"] = url.set(database="river_test").render_as_string(
    hide_password=False
)
env["BUSINESS_WORKER_ENABLED"] = "false"
backend = root / "backend"
subprocess.run(
    ["uv", "run", "alembic", "upgrade", "head"], cwd=backend, env=env, check=True
)
subprocess.run(
    [
        "uv",
        "run",
        "pytest",
        *(sys.argv[1:] or ["tests"]),
        "-q",
        "--junitxml=../.local/backend-results.xml",
    ],
    cwd=backend,
    env=env,
    check=True,
)
