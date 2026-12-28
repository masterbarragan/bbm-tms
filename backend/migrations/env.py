from alembic import context
from sqlalchemy import create_engine

from tms.core.config import get_settings
from tms.core.db import Base
from tms.core.registry import import_models

import_models()


def run() -> None:
    # Tests pass their own URL. Everything else uses DATABASE_URL.
    url = context.config.attributes.get("url") or get_settings().database_url
    engine = create_engine(url)
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=Base.metadata,
            compare_server_default=True,
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    raise SystemExit("Offline migrations are not supported. Connect to a database.")
run()
