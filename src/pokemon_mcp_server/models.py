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

