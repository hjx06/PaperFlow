"""使用相对 argv[0] 防止 Windows MySQL 截断中文路径。"""
import subprocess
from pathlib import Path

runtime = Path(__file__).resolve().parents[1] / ".runtime"
base = runtime / "mysql8"
with (runtime / "mysql.err.log").open("wb") as log:
    process = subprocess.Popen(
        ["bin/mysqld.exe", "--no-defaults", "--port=3308",
         "--bind-address=127.0.0.1", "--mysqlx=OFF", "--console"],
        executable=str(base / "bin/mysqld.exe"), cwd=base,
        creationflags=subprocess.CREATE_NO_WINDOW,
        stdout=log, stderr=log, stdin=subprocess.DEVNULL,
    )
    print(process.pid)
