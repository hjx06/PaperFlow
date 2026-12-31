"""单实例 CPU 推理，Chroma 只保存 ID、版本、用户和向量。"""

import os
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from functools import lru_cache
from multiprocessing import get_context
from pathlib import Path
from threading import RLock
from typing import Any

from app.core.config import ROOT, settings

lock = RLock()
REV = "4de13258303883538bd53b696b452bf8099f0858"
os.environ.update(
    ANONYMIZED_TELEMETRY="False",
    HF_HUB_OFFLINE="1",
    TOKENIZERS_PARALLELISM="false",
    RAYON_NUM_THREADS="2",
)


def spec() -> str:
    return f"{settings.embedding_model}@{REV}:int8-cls"


def available() -> bool:
    root = ROOT / settings.model_dir
    return settings.embedding_model == "BAAI/bge-m3" and all(
        (root / n).is_file() and (root / n).stat().st_size == s
        for n, s in [("model_int8.onnx", 568456694), ("tokenizer.json", 17082821)]
    )


@lru_cache(maxsize=1)
def engine(root: Path) -> tuple[Any, Any]:
    import onnxruntime as ort
    from tokenizers import Tokenizer

    tok = Tokenizer.from_file(str(root / "tokenizer.json"))
    tok.no_truncation()
    tok.enable_padding(pad_id=1, pad_token="<pad>")
    opt = ort.SessionOptions()
    opt.intra_op_num_threads = settings.embedding_threads
    opt.inter_op_num_threads = 1
    opt.enable_cpu_mem_arena = False
    opt.enable_mem_pattern = False
    opt.add_session_config_entry("session.disable_prepacking", "1")
    return tok, ort.InferenceSession(
        str(root / "model_int8.onnx"), opt, providers=["CPUExecutionProvider"]
    )


# ORT 初始化会长时间占有 GIL。Web 进程只负责派发，不加载第二份权重。
pool: ProcessPoolExecutor | None = None
loaded = False


def start() -> None:
    global pool
    pool = ProcessPoolExecutor(max_workers=1, mp_context=get_context("spawn"))


def close() -> None:
    global pool, loaded
    with lock:
        if pool:
            pool.shutdown(wait=True, cancel_futures=True)
            pool = None
        loaded = False


def load() -> None:
    encode([])


def encode(texts: list[str]) -> list[list[float]]:
    global loaded
    with lock:
        try:
            data = pool.submit(_infer, texts).result() if pool else _infer(texts)
        except BrokenProcessPool:
            close()
            start()
            raise
        loaded = True
        return data


def _infer(texts: list[str]) -> list[list[float]]:
    import numpy as np

    with lock:
        tokenizer, session = engine(ROOT / settings.model_dir)
        if not texts:
            return []
        batch = tokenizer.encode_batch(texts)
        ids = np.asarray([t.ids for t in batch], dtype=np.int64)
        if ids.shape[1] > 8192:
            raise ValueError("tokens")
        inputs = {
            "input_ids": ids,
            "attention_mask": np.asarray(
                [t.attention_mask for t in batch], dtype=np.int64
            ),
            "token_type_ids": np.zeros_like(ids),
        }
        hidden = session.run(
            None, {k.name: inputs[k.name] for k in session.get_inputs()}
        )[0]
        vec = hidden[:, 0, :] if hidden.ndim == 3 else hidden
        norms = np.linalg.norm(vec, axis=1, keepdims=True)
        if (
            vec.shape != (len(texts), 1024)
            or not np.isfinite(norms).all()
            or np.any(norms == 0)
        ):
            raise ValueError("embedding")
        return (vec / norms).tolist()


@lru_cache(maxsize=2)
def client(path: Path) -> Any:
    import chromadb
    from chromadb.config import Settings

    return chromadb.PersistentClient(
        path=str(path), settings=Settings(anonymized_telemetry=False, allow_reset=False)
    )


def collection() -> Any:
    return client(ROOT / settings.vector_dir).get_or_create_collection(
        "paperflow_m3_v1", metadata={"hnsw:space": "cosine"}, embedding_function=None
    )


def upsert(uid: int, version: int, ids: list[str], texts: list[str]) -> None:
    with lock:
        vectors = encode(texts)
        collection().upsert(
            ids=ids,
            embeddings=vectors,
            metadatas=[{"owner": uid, "version": version} for _ in ids],
        )


def where(uid: int, versions: list[int]) -> dict:
    return {"$and": [{"owner": uid}, {"version": {"$in": versions}}]}


def verify(uid: int, version: int, ids: list[str]) -> bool:
    with lock:
        data = collection().get(where=where(uid, [version]), include=[])
        return bool(ids) and sorted(data["ids"]) == sorted(ids)


def remove(uid: int, version: int) -> None:
    with lock:
        if (ROOT / settings.vector_dir / "chroma.sqlite3").exists():
            collection().delete(where=where(uid, [version]))


def nearest(
    uid: int, versions: list[int], query: str, k: int
) -> list[tuple[str, float]]:
    with lock:
        if not (ROOT / settings.vector_dir / "chroma.sqlite3").is_file():
            raise FileNotFoundError
        data = collection().query(
            query_embeddings=encode([query]),
            where=where(uid, versions),
            n_results=k,
            include=["distances"],
        )
        return [
            (key, 1 - dist)
            for key, dist in zip(data["ids"][0], data["distances"][0], strict=True)
        ]
