"""Application configuration."""
import os
from typing import Literal
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment."""
    
    # Application
    app_name: str = "SLOM Registry"
    app_env: Literal["development", "production"] = "development"
    debug: bool = True
    
    # Demo mode - uses local user store instead of external identity
    demo_mode: bool = True
    
    # JWT Configuration
    jwt_secret_key: str = "slom-registry-secret-key-change-in-production"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60 * 24  # 24 hours
    
    # Databricks Lakebase Configuration
    databricks_host: str = ""
    databricks_token: str = ""
    databricks_http_path: str = ""
    databricks_catalog: str = "slom_registry"
    databricks_schema: str = "main"
    
    # CORS
    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:3000"]
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
