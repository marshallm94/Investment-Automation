"""Database configuration and session management using SQLModel."""

from collections.abc import Generator

from sqlmodel import Session, create_engine

from src.config import settings

engine = create_engine(settings.database_url)


def get_session() -> Generator[Session, None, None]:
    """Get a database session."""
    with Session(engine) as session:
        yield session
