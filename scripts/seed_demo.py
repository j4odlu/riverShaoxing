"""Manual local demo initializer: uv run python scripts/seed_demo.py --confirm-demo."""

import argparse
import json
from pathlib import Path
import os

# Settings resolves .env relative to backend, matching the official template.
root = Path(__file__).resolve().parents[1]
os.chdir(root / "backend")
from sqlmodel import Session  # noqa: E402
from app.core.db import engine, init_db  # noqa: E402
from app.demo_data import seed_demo, validate_demo_environment  # noqa: E402

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--confirm-demo", action="store_true", required=True)
parser.parse_args()
validate_demo_environment()
with Session(engine) as session:
    init_db(session)
    accounts = seed_demo(session)
output = root / ".local/demo-accounts.json"
previous = json.loads(output.read_text(encoding="utf-8")) if output.exists() else {}
for key, account in accounts.items():
    if account["password"] is None:
        account["password"] = previous.get(key, {}).get("password")
output.parent.mkdir(exist_ok=True)
output.write_text(json.dumps(accounts, ensure_ascii=False, indent=2), encoding="utf-8")
print(
    "Local demonstration data ready; credentials saved to ignored .local/demo-accounts.json"
)
