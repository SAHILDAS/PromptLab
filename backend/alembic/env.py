from alembic import context
from app import models
from app.config import Settings
from app.db import build_engine

url = context.config.attributes.get("database_url") or Settings.from_env().database_url
metadata = models.Base.metadata

if context.is_offline_mode():
    context.configure(url=url, target_metadata=metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = build_engine(url)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()
