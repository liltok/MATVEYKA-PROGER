"""Схема и доступ к БД через SQLAlchemy Core."""
from sqlalchemy import Column, DateTime, Integer, MetaData, String, Table, Text, create_engine, func, text

from .config import Config

engine = create_engine(Config.DATABASE_URL, pool_pre_ping=True, future=True)
metadata = MetaData()

animals = Table(
    "animals", metadata,
    Column("id", Integer, primary_key=True),
    Column("name", String(80), nullable=False),
    Column("species", String(20), nullable=False),       # dog / cat / other
    Column("age_months", Integer),
    Column("story", Text),
    Column("photo_key", String(255), nullable=False),
    Column("card_key", String(255)),                    # заполняет воркер
    Column("status", String(20), nullable=False, server_default="new"),
    Column("arrived_at", DateTime(timezone=True), server_default=func.now()),
)


def create_schema():
    """Создаёт таблицы. На PostgreSQL под advisory-lock, чтобы реплики не мешали друг другу."""
    with engine.begin() as conn:
        if conn.dialect.name == "postgresql":
            conn.execute(text("SELECT pg_advisory_xact_lock(777001)"))
        metadata.create_all(conn, checkfirst=True)
