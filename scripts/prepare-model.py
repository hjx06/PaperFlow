"""显式准备 BGE-M3 CPU 权重。运行服务时不联网。"""

import argparse
import hashlib
import time
import urllib.request
from pathlib import Path

import httpx

FILES = {
    "tokenizer.json": (
        "BAAI/bge-m3",
        "5617a9f61b028005a4858fdac845db406aefb181",
        17082821,
        "6710678b12670bc442b99edc952c4d996ae309a7020c1fa0096dd245c2faf790",
    ),
    "model_int8.onnx": (
        "Xenova/bge-m3",
        "4de13258303883538bd53b696b452bf8099f0858",
        568456694,
        "a206e10e995aa2a833924bcd725ba5dd6c3425cd34bac3cf2b5677cd2a1c51d6",
    ),
}


def valid(path: Path, size: int, digest: str) -> bool:
    if not path.exists() or path.stat().st_size != size:
        return False
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == digest


def prepare(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    for name, (repo, rev, size, digest) in FILES.items():
        dest = root / name
        if valid(dest, size, digest):
            print(name, "verified")
            continue
        part = root / (name + ".part")
        url = f"https://huggingface.co/{repo}/resolve/{rev}/onnx/{name}"
        print(url, flush=True)
        for attempt in range(6):
            pos = part.stat().st_size if part.exists() else 0
            if pos >= size:
                pos = 0
            try:
                with httpx.stream(
                    "GET",
                    url,
                    headers={"Range": f"bytes={pos}-"} if pos else {},
                    proxy=urllib.request.getproxies().get("https"),
                    trust_env=False,
                    follow_redirects=True,
                    timeout=45,
                ) as r:
                    if r.status_code not in (200, 206):
                        raise ValueError(r.status_code)
                    if r.status_code == 206 and not r.headers[
                        "content-range"
                    ].startswith(f"bytes {pos}-"):
                        raise ValueError("invalid range")
                    with part.open("ab" if r.status_code == 206 else "wb") as f:
                        for block in r.iter_bytes(1024 * 1024):
                            f.write(block)
                            if f.tell() // (1024 * 1024) % 8 == 0:
                                print(
                                    name,
                                    round(100 * f.tell() / size, 1),
                                    "%",
                                    flush=True,
                                )
                if valid(part, size, digest):
                    part.replace(dest)
                    print(name, size, "verified", flush=True)
                    break
            except (httpx.HTTPError, ValueError) as exc:
                print("retry", type(exc).__name__, str(exc)[:35], flush=True)
            time.sleep(2 + attempt)
        else:
            raise SystemExit("下载未通过校验，请检查网络后重试")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument(
        "--dir",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "models-cache/bge-m3",
    )
    prepare(cli.parse_args().dir)
