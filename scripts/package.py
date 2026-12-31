"""Package project sources without build outputs or local state."""

import subprocess
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

base = Path(__file__).resolve().parents[1]
output = base / ".runtime/stage11/PaperFlow-source.zip"
output.parent.mkdir(parents=True, exist_ok=True)
paths = (
    subprocess.check_output(
        ["git", "ls-files", "-z", "--cached"],
        cwd=base,
    )
    .decode()
    .split("\0")
)
with ZipFile(output, "w", ZIP_DEFLATED) as archive:
    for name in sorted(set(paths) - {""}):
        p = base / name
        if not p.is_file() or p.is_symlink() or not p.resolve().is_relative_to(base):
            continue
        if name.split("/")[0] not in {
            "backend",
            "frontend",
            "database",
            "scripts",
            "docs",
            ".agents",
            "README.md",
            "AGENTS.md",
            ".gitignore",
        }:
            continue
        if any(
            part
            in {
                ".git",
                ".runtime",
                "node_modules",
                "dist",
                "storage",
                "models-cache",
                ".venv",
                "__pycache__",
                "vectors",
                "logs",
                "coverage",
            }
            or (part.startswith(".env") and part != ".env.example")
            for part in p.parts
        ):
            continue
        if p.suffix.lower() not in {
            ".py",
            ".ini",
            ".mako",
            ".md",
            ".txt",
            ".toml",
            ".lock",
            ".ts",
            ".js",
            ".mjs",
            ".vue",
            ".css",
            ".json",
            ".html",
            ".sql",
            ".ps1",
            ".example",
            ".svg",
            ".yaml",
            ".yml",
            "",
            ".cjs",
        }:
            continue
        archive.write(p, name)
with ZipFile(output) as archive:
    assert not archive.testzip()
    for name in [
        "backend/serve.py",
        "backend/.env.example",
        "frontend/package-lock.json",
        "scripts/setup.ps1",
        "backend/alembic/versions/0011_events.py",
        "database/schema.sql",
    ]:
        archive.getinfo(name)
    print(len(archive.namelist()), "files verified")
