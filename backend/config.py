"""
配置管理模块
集中管理所有配置项
"""

from typing import Optional
from pydantic import BaseModel, Field


class Settings(BaseModel):
    """应用配置"""

    APP_NAME: str = "Generic Agent API"
    APP_VERSION: str = "2.0.0"
    DEBUG: bool = False

    HOST: str = "0.0.0.0"
    PORT: int = 8000

    DEEPSEEK_API_KEY: Optional[str] = None
    AMAP_MAPS_API_KEY: Optional[str] = None

    RECURSION_LIMIT: int = 25
    MAX_CONVERSATION_HISTORY: int = 20
    MAX_INPUT_LENGTH: int = 200
    MAX_OUTPUT_LENGTH: int = 300

    CORS_ORIGINS: list[str] = Field(default_factory=lambda: ["*"])
    CORS_ALLOW_CREDENTIALS: bool = True
    CORS_ALLOW_METHODS: list[str] = Field(default_factory=lambda: ["*"])
    CORS_ALLOW_HEADERS: list[str] = Field(default_factory=lambda: ["*"])

    LOG_LEVEL: str = "INFO"
    LOG_DIR: str = "logs"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = True


settings = Settings()


def get_settings() -> Settings:
    """获取配置实例"""
    return settings
