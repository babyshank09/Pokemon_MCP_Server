import os
import json 
from dataclasses import dataclass, field 
from dotenv import load_dotenv
from urllib.parse import quote_plus 


load_dotenv() 


@dataclass
class Settings:

    PORT: int = int(os.getenv("PORT", 10000))
    SCALEKIT_ENVIRONMENT_URL: str | None = os.getenv("SCALEKIT_ENVIRONMENT_URL")
    SCALEKIT_CLIENT_ID: str | None = os.getenv("SCALEKIT_CLIENT_ID")
    SCALEKIT_CLIENT_SECRET: str | None = os.getenv("SCALEKIT_CLIENT_SECRET")

    SCALEKIT_METADATA_JSON_RESPONSE: dict = field(default_factory=lambda: json.loads(os.getenv("SCALEKIT_POKEAPI_METADATA_JSON_RESPONSE") or "{}"))
    SCALEKIT_RESOURCE_NAME: str | None = os.getenv("SCALEKIT_POKEAPI_RESOURCE_NAME")
    SCALEKIT_AUDIENCE_NAME: str | None = os.getenv("SCALEKIT_POKEAPI_AUDIENCE_NAME")
    SCALEKIT_RESOURCE_METADATA_URL: str | None = os.getenv("SCALEKIT_POKEAPI_RESOURCE_METADATA_URL")

    ADMIN_EMAIL_ID: str | None = os.getenv("ADMIN_EMAIL_ID")

    SQLALCHEMY_DATABASE_URL = (
        f"postgresql://{os.getenv('DB_USER')}:{quote_plus(os.getenv('DB_PASSWORD', ''))}"
        f"@{os.getenv('DB_HOST')}:{os.getenv('DB_PORT')}/{os.getenv('DB_NAME')}"
    ) 



pokeapi_mcp_settings = Settings()
