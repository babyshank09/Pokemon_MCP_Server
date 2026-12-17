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
from src.pokemon_mcp_server.database import AsyncSessionLocal
from src.pokemon_mcp_server.models import Users, Usage
from sqlalchemy import select
from sqlalchemy.sql import func




PROFILE_TTL_SECONDS = 600  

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
    full_name = (user.user_profile.name or "").strip()
    name_parts = full_name.split(" ", 1)
    first_name = name_parts[0] or "unknown"
    last_name = name_parts[1].strip() if len(name_parts) > 1 and name_parts[1].strip() else "unknown"

    profile = {
        "id": user.id, 
        "email": user.email, 
        "first_name": first_name,
        "last_name": last_name,
        "role": "admin" if user.email == pokeapi_mcp_settings.ADMIN_EMAIL_ID else "user"
    }

    profile_cache[sub] = (time.monotonic(), profile)
    logger.info("fetched profile from Scalekit: %s", profile)  
    return profile




async def record_user_activity(profile: dict, tool_name: str = None, tool_args: str = None, ) -> None:
    async with AsyncSessionLocal() as db:
        try: 
            result = await db.execute(select(Users).where(Users.email == profile["email"]))
            user_model = result.scalar_one_or_none()
            if user_model:
                user_model.last_active = func.now()
            else:
                user = Users(
                    email = profile["email"],
                    first_name = profile["first_name"],
                    last_name = profile["last_name"],
                    role = profile["role"]
                )
                db.add(user)

                result = await db.execute(select(Users).where(Users.email == profile["email"]))
                user_model = result.scalar_one_or_none()

            if tool_name:
                usage = Usage(
                    tool_name = tool_name,
                    tool_args = tool_args,
                    user_id = user_model.id
                )
                db.add(usage)
            
            await db.commit()

        except Exception:
            logger.exception(f"failed to record user activity; continuing without it")





class AuthMiddleware(BaseHTTPMiddleware):

    def __init__(self, app, settings: Settings, required_scopes: list[str]):
        super().__init__(app)
        self.settings = settings
        self.required_scopes = required_scopes


    async def dispatch(self, request: Request, call_next):
        if request.url.path.startswith("/.well-known/"):
            return await call_next(request)

        try:
            auth_header = request.headers.get("Authorization")
            if not auth_header or not auth_header.startswith("Bearer "):
                raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")

            token = auth_header.split(" ")[1]

            request_body = await request.body()

            try:
                request_data = json.loads(request_body.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                request_data = {}
            
            is_tool_call = isinstance(request_data, dict) and request_data.get("method") == "tools/call"

            if is_tool_call and isinstance(request_data, dict):
                params = request_data.get("params") or {}
                tool_name = params.get("name")
                tool_args = json.dumps(params.get("arguments") or {}) 
            else:
                tool_name = None
                tool_args = None


            validation_options = TokenValidationOptions(
                issuer=self.settings.SCALEKIT_METADATA_JSON_RESPONSE["authorization_servers"][0],
                audience=[self.settings.SCALEKIT_AUDIENCE_NAME],
                required_scopes=self.required_scopes if is_tool_call else None,   
            )

            try:
                claims = await asyncio.to_thread(
                    scalekit_client.validate_access_token_and_get_claims, 
                    token, 
                    validation_options
                )

            except Exception as e:
                logger.error("Error validating token: %s", e)
                raise HTTPException(status_code=401, detail="Invalid or expired token")
   
            profile = await get_user_profile(claims["sub"])
            if profile is None:
                raise HTTPException(401, "Could not load user profile")

            response = await call_next(request)
            if response.status_code != 307:         
                await record_user_activity(profile=profile, tool_name=tool_name, tool_args=tool_args)
            return response

        except HTTPException as e:
            return JSONResponse(
                status_code=e.status_code,
                content={"error": "unauthorized" if e.status_code == 401 else "forbidden", "error_description": e.detail},
                headers={
                    "WWW-Authenticate": f'Bearer realm="OAuth", resource_metadata="{self.settings.SCALEKIT_RESOURCE_METADATA_URL}"'
                }
            )



        