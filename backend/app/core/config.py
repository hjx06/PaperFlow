import os
from pathlib import Path

from pydantic import Field, PositiveInt, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / "backend/.env", env_file_encoding="utf-8", extra="ignore"
    )
    app_name: str = "PaperFlow"
    environment: str = "development"
    host: str = "127.0.0.1"
    port: PositiveInt = Field(8000, le=65535)
    debug: bool = False
    db_host: str = "127.0.0.1"
    db_port: PositiveInt = Field(3308, le=65535)
    db_name: str = "paperflow"
    db_user: str = ""
    db_password: SecretStr = SecretStr("")
    jwt_secret: SecretStr = SecretStr("")
    token_minutes: PositiveInt = 20
    llm_base_url: str = "https://api.deepseek.com"
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = "deepseek-flash"
    llm_selection_limit: PositiveInt = Field(6000, le=12000)
    llm_question_limit: PositiveInt = Field(500, le=2000)
    llm_per_minute: PositiveInt = Field(8, le=120)
    llm_max_tokens: PositiveInt = Field(2048, le=8192)
    llm_idle_timeout: PositiveInt = 20
    llm_connect_timeout: PositiveInt = 5
    llm_read_timeout: PositiveInt = 15
    llm_timeout: PositiveInt = 60
    compare_budget: int = Field(12000, ge=1000, le=24000)
    review_budget: int = Field(9000, ge=1000, le=20000)
    qa_budget: int = Field(4400, ge=500, le=9000)
    qa_excerpt: int = Field(1100, ge=200, le=2400)
    qa_sources: int = Field(6, ge=5, le=8)
    model_dir: Path = Path("models-cache/bge-m3")
    embedding_batch: PositiveInt = Field(2, le=4)
    embedding_threads: PositiveInt = Field(3, le=8)
    chunk_size: PositiveInt = Field(480, ge=128, le=640)
    chunk_overlap: int = Field(72, ge=0, le=96)
    retrieval_candidates: int = Field(20, ge=10, le=100)
    embedding_model: str = "BAAI/bge-m3"
    storage_dir: Path = Path("storage")
    vector_dir: Path = Path("storage/vectors")
    max_file_mb: PositiveInt = 50
    cors_origins: list[str] = ["http://localhost:5173"]

    @property
    def database_url(self) -> URL | None:
        """未配置凭据时跳过连接，避免向已有服务尝试默认密码。"""
        if not self.db_user or not self.db_password.get_secret_value():
            return None
        return URL.create(
            "mysql+asyncmy",
            username=self.db_user,
            password=self.db_password.get_secret_value(),
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
            query={"charset": "utf8mb4"},
        )


# 隔离库的测试进程由脚本显式提供配置，不读取开发 .env。
settings = (
    Settings(_env_file=None)
    if os.getenv("DB_NAME", "").startswith("paperflow_test_")
    else Settings()
)
