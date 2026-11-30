"""Run only as a controlled ECS migration task, never in web container startup."""
import os
import subprocess

import psycopg
from psycopg import sql
from sqlalchemy.engine import URL


def main():
    url = URL.create("postgresql+psycopg", username=os.environ["ADMIN_USER"],
        password=os.environ["ADMIN_PASSWORD"], host=os.environ["DB_HOST"],
        database=os.getenv("DB_NAME", "orders"), query={"sslmode": "verify-full",
        "sslrootcert": "/app/certs/global-bundle.pem"})
    params = dict(host=os.environ["DB_HOST"], dbname=os.getenv("DB_NAME", "orders"),
        user=os.environ["ADMIN_USER"], password=os.environ["ADMIN_PASSWORD"],
        sslmode="verify-full", sslrootcert="/app/certs/global-bundle.pem", connect_timeout=10)
    with psycopg.connect(**params, autocommit=True) as connection:
        # Session lock serializes role setup and migrations across deployment attempts.
        locked = connection.execute("SELECT pg_try_advisory_lock(735190)").fetchone()[0]
        if not locked:
            raise RuntimeError("Another migration is running")
        try:
            username = os.environ["DB_USER"]
            if not connection.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (username,)).fetchone():
                connection.execute(sql.SQL("CREATE ROLE {} LOGIN").format(sql.Identifier(username)))
            connection.execute(sql.SQL("ALTER ROLE {} PASSWORD {}").format(sql.Identifier(username), sql.Literal(os.environ["DB_PASSWORD"])))
            env = dict(os.environ, DATABASE_URL=url.render_as_string(hide_password=False))
            subprocess.run(["alembic", "upgrade", "head"], env=env, check=True, timeout=300)
            connection.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
            connection.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(sql.Identifier(params["dbname"]), sql.Identifier(username)))
            connection.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(sql.Identifier(username)))
            connection.execute(sql.SQL("GRANT SELECT, INSERT ON orders TO {}").format(sql.Identifier(username)))
        finally:
            connection.execute("SELECT pg_advisory_unlock(735190)")
    print("Schema migration and runtime grants completed")


if __name__ == "__main__":
    main()
