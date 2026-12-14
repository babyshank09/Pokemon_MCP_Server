from sqlalchemy.orm import sessionmaker, declarative_base
from src.pokemon_mcp_server.config import pokeapi_mcp_settings
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker


async_engine = create_async_engine(pokeapi_mcp_settings.SQLALCHEMY_DATABASE_URL, pool_pre_ping=True, connect_args={"connect_timeout": 5})   

AsyncSessionLocal = async_sessionmaker(async_engine, expire_on_commit=False)

Base = declarative_base() 