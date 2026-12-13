import logging 
import json 
import asyncio
import time
from fastapi import HTTPException, Request 
from fastapi.security import HTTPBearer 
from fastapi.responses import JSONResponse 
from scalekit import ScalekitClient 
from scalekit.common.scalekit import TokenValidationOptions 
from starlette.middleware.base import BaseHTTPMiddleware
from src.pokemon_mcp_server.config import Settings, pokeapi_mcp_settings


logging.basicConfig(
    level = logging.INFO,
    format = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

security = HTTPBearer()


scalekit_client = ScalekitClient(
    pokeapi_mcp_settings.SCALEKIT_ENVIRONMENT_URL,
    pokeapi_mcp_settings.SCALEKIT_CLIENT_ID,
    pokeapi_mcp_settings.SCALEKIT_CLIENT_SECRET
) 

PROFILE_TTL_SECONDS = 600                              
profile_cache: dict[str, tuple[float, dict]] = {}       

async def get_user_profile(sub: str) -> dict | None:
    cached = profile_cache.get(sub)
    if cached and time.monotonic() - cached[0] < PROFILE_TTL_SECONDS:
        return cached[1]                                  

    try:
        response, _ = await asyncio.to_thread(scalekit_client.users.get_user, sub)
    except Exception as e:
        logger.warning("get_user failed for %s: %s", sub, e)
        return cached[1] if cached else None               

    user = response.user
    profile = {"id": user.id, "email": user.email, "name": user.user_profile.name}
    profile_cache[sub] = (time.monotonic(), profile)
    logger.info("fetched profile from Scalekit: %s", profile)  
    return profile



class AuthMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, settings: Settings, required_scopes: list[str]):
        super().__init__(app)
        self.settings = settings
        self.required_scopes = required_scopes

    async def dispatch(self, request:Request, call_next):
        if request.url.path.startswith(".well-known"):
            return await call_next(request)

        try:
            auth_header = request.headers.get("Authorization")
            if not auth_header or not auth_header.startswith("Bearer "):
                raise HTTPException(status_code=401, detail="Missing or Invalid Authorization header")

            token = auth_header.split(" ")[1]
            request_body = await request.body()

            try:
                request_data = json.loads(request_body.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                request_data = {}

            is_tool_call = request_data.get("method") == "tools/call"

            validation_options = TokenValidationOptions(
                issuer = pokeapi_mcp_settings.SCALEKIT_METADATA_JSON_RESPONSE["authorization_servers"][0],
                audience = pokeapi_mcp_settings.SCALEKIT_AUDIENCE_NAME,
                required_scopes= self.required_scopes if is_tool_call else None
            )

            try:
                claims = scalekit_client.validate_access_token_and_get_claims(token, validation_options) 
            except Exception as e:
                logger.error("Error validating token: %s", e)
                raise HTTPException(status_code=401, detail="Invalid or expired token")

            request.state.user = claims         
            request.state.profile = await get_user_profile(claims["sub"])

            return await call_next(request)

        except HTTPException as e:
            return JSONResponse(
                status_code=e.status_code,
                content={"error": "unauthorized" if e.status_code == 401 else "forbidden", "error_description": e.detail},
                headers={
                    "WWW-Authenticate": f'Bearer realm="OAuth", resource_metadata="{self.settings.SCALEKIT_RESOURCE_METADATA_URL}"'
                }
            )

