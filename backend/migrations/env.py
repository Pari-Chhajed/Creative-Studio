from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import make_url

from app.config import get_settings
from app.database import Base, build_engine
from app import models  # noqa: F401  (register tables)

config = context.config
target_metadata = Base.metadata
url = get_settings().database_url
is_sqlite = make_url(url).get_backend_name() == "sqlite"


def run_migrations_offline() -> None:
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True,
                      dialect_opts={"paramstyle": "named"}, render_as_batch=is_sqlite)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = build_engine(url)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata,
                          render_as_batch=is_sqlite, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
