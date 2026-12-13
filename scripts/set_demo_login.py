"""本地演示用：设置演示账号的用户名与密码（仅本地演示库使用）。

用法：uv run python scripts/set_demo_login.py --username demo --password demo
不改动其他账号，不用于生产环境。
"""

import argparse
import os
from pathlib import Path

root = Path(__file__).resolve().parents[1]
os.chdir(root / "backend")

from sqlmodel import Session, select  # noqa: E402

from app.core.db import engine  # noqa: E402
from app.core.security import get_password_hash  # noqa: E402
from app.models import User  # noqa: E402

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--email", default="demo@river.demo")
parser.add_argument("--username", default="demo")
parser.add_argument("--password", default="demo")
args = parser.parse_args()

with Session(engine) as session:
    user = session.exec(select(User).where(User.email == args.email)).first()
    if not user:
        raise SystemExit(f"演示账号不存在：{args.email}（先创建该用户）")
    user.username = args.username
    user.hashed_password = get_password_hash(args.password)
    user.auth_version = user.auth_version + 1
    session.add(user)
    session.commit()
    print(f"演示登录已设置：{user.username} / {user.email}")
