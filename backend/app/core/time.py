from datetime import UTC, datetime


def utc_now() -> datetime:
    """MySQL DATETIME 不含时区，连接与应用均以 UTC 写入。"""
    return datetime.now(UTC).replace(tzinfo=None, microsecond=0)
