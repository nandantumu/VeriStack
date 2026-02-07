"""Database session management."""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from functools import lru_cache
import os

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://veristack:veristack@localhost:5432/veristack")

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_size=20,  # Increase from default 5 to handle concurrent requests
    max_overflow=30,  # Increase from default 10 to handle bursts
    pool_recycle=3600,  # Recycle connections after 1 hour to prevent stale connections
    pool_timeout=30,  # Timeout for getting connection from pool
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Session:
    """Dependency for FastAPI to get database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
