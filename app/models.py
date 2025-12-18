from sqlalchemy import Column, MetaData, String, Table, Text, create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

from .config import get_settings

settings = get_settings()
engine: Engine = create_engine(
    settings.database_url,
    future=True,
    connect_args={"check_same_thread": False}
    if settings.database_url.startswith("sqlite")
    else {},
)
metadata = MetaData()

messages = Table(
    "messages",
    metadata,
    Column("message_id", String, primary_key=True),
    Column("from_msisdn", String, nullable=False),
    Column("to_msisdn", String, nullable=False),
    Column("ts", String, nullable=False),
    Column("text", Text),
    Column("created_at", String, nullable=False),
)


def init_db() -> None:
    metadata.create_all(engine)


SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def db_ready() -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(messages.select().limit(1))
        return True
    except OperationalError:
        return False


# Ensure table exists on import (in addition to FastAPI startup)
init_db()
