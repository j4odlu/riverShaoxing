"""Manual local-only M2 fixtures: uv run python scripts/seed_m2.py --confirm-demo."""

import argparse
import json
import os
from pathlib import Path

root = Path(__file__).resolve().parents[1]
os.chdir(root / "backend")
from sqlmodel import Session  # noqa: E402
from app.core.db import engine, init_db  # noqa: E402
from app.demo_data import validate_demo_environment  # noqa: E402
from app.demo_m2 import seed_m2  # noqa: E402

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--confirm-demo", action="store_true", required=True)
parser.parse_args()
validate_demo_environment()
with Session(engine) as session:
    init_db(session)
    accounts = seed_m2(session)
file = root / ".local/demo-accounts.json"
previous = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}
for key, account in accounts.items():
    if account["password"] is None:
        account["password"] = previous.get(key, {}).get("password")
file.parent.mkdir(exist_ok=True)
file.write_text(json.dumps(accounts, ensure_ascii=False, indent=2), encoding="utf-8")
print(
    "M2 local fixtures ready. Random credentials are in ignored .local/demo-accounts.json"
)
