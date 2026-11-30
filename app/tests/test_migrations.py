from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text


def test_initial_migration_is_repeatable_and_enforces_idempotency(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'migrations.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    configuration = Config("alembic.ini")
    command.upgrade(configuration, "head")
    command.upgrade(configuration, "head")
    engine = create_engine(url)
    constraints = inspect(engine).get_unique_constraints("orders")
    assert any(c["column_names"] == ["idempotency_key"] for c in constraints)
    with engine.connect() as connection:
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar() == "001"
    engine.dispose()
