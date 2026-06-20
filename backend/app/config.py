"""配置管理模块。"""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """应用配置类。"""
    
    database_url: str = "sqlite:///./study_lamp.db"
    llm_api_key: str = ""
    llm_api_base: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    log_level: str = "INFO"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()