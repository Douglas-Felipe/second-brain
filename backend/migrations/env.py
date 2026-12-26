import os

from alembic import context

from second_brain.infrastructure.persistence.engine import create_db_engine

engine = create_db_engine(os.environ["DATABASE_URL"])
with engine.connect() as connection:
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()
