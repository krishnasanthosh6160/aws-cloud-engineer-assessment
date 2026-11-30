import hashlib
import hmac
import json
import logging
import time
from datetime import timezone
from contextlib import asynccontextmanager
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.models import Order

logger = logging.getLogger("orders")
logging.basicConfig(level=logging.INFO, format="%(message)s")


class Item(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sku: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    quantity: int = Field(ge=1, le=1000, strict=True)
    unit_price_cents: int = Field(ge=1, le=100_000_000, strict=True)


class OrderInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    items: list[Item] = Field(min_length=1, max_length=100)


def public_order(order):
    result = {name: getattr(order, name) for name in (
        "id", "customer_id", "currency", "items", "total_cents", "status", "created_at"
    )}
    result["created_at"] = order.created_at.replace(tzinfo=timezone.utc) if order.created_at.tzinfo is None else order.created_at.astimezone(timezone.utc)
    return result


def create_app(settings=None):
    settings = settings or Settings.from_env()
    sqlite = str(settings.database_url).startswith("sqlite")
    kwargs = {"connect_args": {"check_same_thread": False}} if sqlite else {
        "pool_size": settings.pool_size, "max_overflow": settings.pool_overflow,
        "pool_timeout": 3, "pool_recycle": 300,
        "connect_args": {"connect_timeout": 3, "options": "-c statement_timeout=5000 -c lock_timeout=3000"},
    }
    engine = create_engine(settings.database_url, pool_pre_ping=True, **kwargs)
    sessions = sessionmaker(engine, expire_on_commit=False)

    @asynccontextmanager
    async def lifespan(app):
        yield
        engine.dispose()

    app = FastAPI(title="Order Management API", version="1.0.0", lifespan=lifespan)
    app.state.engine = engine

    def authorize(x_api_key: Annotated[str | None, Header()] = None):
        if not x_api_key or not hmac.compare_digest(x_api_key, settings.api_key):
            raise HTTPException(401, "Invalid API key")

    @app.middleware("http")
    async def access_log(request: Request, call_next):
        request_id = str(uuid4())
        request.state.request_id = request_id
        started = time.monotonic()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        logger.info(json.dumps({"event": "request", "request_id": request_id,
            "method": request.method, "route": getattr(request.scope.get("route"), "path", "unmatched"),
            "status": response.status_code, "duration_ms": round((time.monotonic() - started) * 1000, 2)}))
        return response

    @app.exception_handler(SQLAlchemyError)
    async def database_error(request, exc):
        # Never log SQL parameters, credentials, or the full exception message.
        logger.error(json.dumps({"event": "database_error", "type": type(exc).__name__, "request_id": request.state.request_id}))
        return JSONResponse(status_code=503, content={"detail": "Database temporarily unavailable"}, headers={"Retry-After": "2"})

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/ready")
    def ready():
        with engine.connect() as connection:
            connection.execute(text("SELECT id FROM orders LIMIT 1"))
        return {"status": "ready"}

    @app.post("/orders", status_code=201, dependencies=[Depends(authorize)])
    def create_order(payload: OrderInput, response: Response,
                     idempotency_key: Annotated[str, Header(min_length=8, max_length=128, pattern=r"^[A-Za-z0-9_.:-]+$")]):
        canonical = payload.model_dump(mode="json")
        digest = hashlib.sha256(json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        with sessions() as session:
            order = Order(**canonical, idempotency_key=idempotency_key, request_hash=digest,
                          total_cents=sum(i.quantity * i.unit_price_cents for i in payload.items))
            session.add(order)
            try:
                session.commit()
            except IntegrityError:
                session.rollback()
                order = session.scalar(select(Order).where(Order.idempotency_key == idempotency_key))
                if order is None:
                    raise
                if order.request_hash != digest:
                    raise HTTPException(409, "Idempotency key was already used for a different request")
                response.headers["Idempotency-Replayed"] = "true"
            response.headers["Location"] = f"/orders/{order.id}"
            return public_order(order)

    @app.get("/orders/{order_id}", dependencies=[Depends(authorize)])
    def get_order(order_id: UUID):
        with sessions() as session:
            order = session.get(Order, str(order_id))
            if order is None:
                raise HTTPException(404, "Order not found")
            return public_order(order)

    return app
