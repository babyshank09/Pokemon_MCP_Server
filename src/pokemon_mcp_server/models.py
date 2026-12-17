from src.pokemon_mcp_server.database import Base
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey
from sqlalchemy.sql import func


class Users(Base): 
    __tablename__ = "users" 
    
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True)
    first_name = Column(String(100))
    last_name = Column(String(100))
    last_active = Column(DateTime, onupdate=func.now(), server_default=func.now())
    role = Column(String(50))


class Usage(Base):
    __tablename__ = "usage"

    id = Column(Integer, primary_key=True, index=True)
    tool_name = Column(String(255), nullable=True)
    tool_args = Column(String)
    user_id = Column(Integer, ForeignKey("users.id"),index=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)



