from pathlib import Path


def safe_path(root: Path, relative: str) -> Path:
    """解析软链接后再校验边界，拒绝绝对路径、设备名和 NTFS 数据流。"""
    name = Path(relative)
    target = (root / name).resolve()
    if (
        not relative
        or name.anchor
        or ":" in relative
        or name.is_reserved()
        or root.resolve() not in target.parents
    ):
        raise ValueError("文件路径无效")
    return target
