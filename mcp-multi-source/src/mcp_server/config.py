from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    
    # Github
    github_token: str
    github_api_base: str = "https://api.github.com"
    
    # Notion
    notion_token: str
    notion_api_base: str = "https://api.notion.com"
    
    # HubSpot 
    hubspot_token: str
    hubspot_api_base: str = "https://api.hubspot.com"
    
    # Access Control
    default_scope: str
    allowed_scopes: list[str] = ["read", "write", "admin"]
    
    
    settings = Settings()
    