"""用显式隔离配置运行迁移和 pytest，绝不回退到开发库。"""

import json
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
config = root / ".runtime" / "stage2.json"
if not config.is_file():
    raise SystemExit("请按 README 配置独立的 .runtime/stage2.json")
values = json.loads(config.read_text(encoding="utf-8-sig"))
if not re.fullmatch(r"paperflow_test_[a-z0-9]+", values["DB_NAME"]):
    raise SystemExit("拒绝在非测试库上运行")
env = dict(os.environ)
for key in ("DB_NAME", "DB_USER", "DB_PASSWORD"):
    if not values.get(key):
        raise SystemExit("独立测试库配置不完整")
    env[key] = values[key]
env.update(
    DB_HOST="127.0.0.1",
    DB_PORT="3308",
    CORS_ORIGINS='["http://test","http://localhost:5173"]',
    JWT_SECRET=secrets.token_hex(32),
    LLM_API_KEY="",
    MODEL_DIR=".runtime/pytest-model",
    STORAGE_DIR=".runtime/pytest-storage",
    VECTOR_DIR=".runtime/pytest-vectors",
)
for args in (["alembic", "upgrade", "head"], ["alembic", "check"], ["pytest", "-q"]):
    subprocess.run(
        [sys.executable, "-m", *args], cwd=root / "backend", env=env, check=True
    )
