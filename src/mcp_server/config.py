from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # GitHub
    github_token: str
    github_api_base: str = "https://api.github.com"

    # Notion
    notion_token: str
    notion_version: str = "2022-06-28"

    # HubSpot
    hubspot_token: str
    hubspot_api_base: str = "https://api.hubapi.com"

    # Access control
    default_scope: str = "read"          # "read" | "write" | "admin"
    allowed_scopes: list[str] = ["read", "write", "admin"]

settings = Settings()