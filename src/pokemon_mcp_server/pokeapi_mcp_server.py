import contextlib 
import os
import uvicorn
import json
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from mcp.server.transport_security import TransportSecuritySettings
from src.pokemon_mcp_server.auth import AuthMiddleware
from src.pokemon_mcp_server.pokeapi_mcp import mcp as pokeapi_mcp
from src.pokemon_mcp_server.config import pokeapi_mcp_settings
from src.pokemon_mcp_server import models
from src.pokemon_mcp_server.database import async_engine
import logging


logger = logging.getLogger(__name__)


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        async with async_engine.begin() as conn:
            await conn.run_sync(models.Base.metadata.create_all)
    except Exception as e:
        logger.exception("database unavailable at startup; user activity won't be recorded")

    async with pokeapi_mcp.session_manager.run():
        yield


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

@app.get("/health")
async def health_check():
    return {"status": "healthy"}

@app.get("/.well-known/oauth-protected-resource/pokeapi/mcp")
async def oauth_prtected_resource_metadata():
    """
    OAuth Protected Resource Metadata endpoint for MCP client discovery.
    Required by the MCP specification for authorization server discovery.
    """
    return pokeapi_mcp_settings.SCALEKIT_METADATA_JSON_RESPONSE


allowed_hosts = ["127.0.0.1:*", "localhost:*", "[::1]:*"]
render_host = os.getenv("RENDER_EXTERNAL_HOSTNAME")
if render_host:
    allowed_hosts += [render_host, f"{render_host}:*"]

pokeapi_mcp_server = pokeapi_mcp.streamable_http_app(
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=allowed_hosts,
        allowed_origins=["http://127.0.0.1:*", "http://localhost:*", "http://[::1]:*"]
        + ([f"https://{render_host}"] if render_host else []),
    )
)
app.mount("/pokeapi", AuthMiddleware(app=pokeapi_mcp_server, settings=pokeapi_mcp_settings, required_scopes=["pokeapi:read"]))


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=pokeapi_mcp_settings.PORT,  log_level="debug")









