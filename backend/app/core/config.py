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
    token_minutes: PositiveInt = 60
    llm_base_url: str = "https://api.deepseek.com"
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = "deepseek-chat"
    llm_timeout: PositiveInt = 60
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


settings = Settings()
