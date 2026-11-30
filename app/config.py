import os
from dataclasses import dataclass

from sqlalchemy.engine import URL


@dataclass(frozen=True)
class Settings:
    database_url: str | URL
    api_key: str
    pool_size: int = 5
    pool_overflow: int = 0

    @classmethod
    def from_env(cls):
        url = os.getenv("DATABASE_URL") or URL.create(
            "postgresql+psycopg",
            username=os.environ["DB_USER"],
            password=os.environ["DB_PASSWORD"],
            host=os.environ["DB_HOST"],
            port=int(os.getenv("DB_PORT", "5432")),
            database=os.getenv("DB_NAME", "orders"),
            query={
                "sslmode": os.getenv("DB_SSLMODE", "verify-full"),
                "sslrootcert": os.getenv("DB_SSLROOTCERT", "/app/certs/global-bundle.pem"),
            },
        )
        key = os.environ["API_KEY"]
        if len(key) < 24:
            raise ValueError("API_KEY must contain at least 24 characters")
        return cls(url, key, int(os.getenv("DB_POOL_SIZE", "5")), 0)
