import contextlib 
import uvicorn
import json
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from src.pokemon_mcp_server.auth import AuthMiddleware
from src.pokemon_mcp_server.pokeapi_mcp import mcp as pokeapi_mcp
from src.pokemon_mcp_server.config import pokeapi_mcp_settings


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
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

pokeapi_mcp_server = pokeapi_mcp.streamable_http_app()
app.mount("/pokeapi", AuthMiddleware(app=pokeapi_mcp_server, settings=pokeapi_mcp_settings, required_scopes=["pokeapi:read"]))


if __name__ == "__main__":
    uvicorn.run(app, host="localhost", port=pokeapi_mcp_settings.PORT,  log_level="debug")









