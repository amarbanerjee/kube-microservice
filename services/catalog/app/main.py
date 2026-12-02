from __future__ import annotations

import json
import logging
import os
import time
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlmodel import Field, Session, SQLModel, create_engine, select
from services.database import get_database_connect_args, get_database_url

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("catalog")
DATABASE_URL = get_database_url()
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    connect_args=get_database_connect_args(DATABASE_URL),
)
cache = Redis.from_url(REDIS_URL, decode_responses=True, socket_connect_timeout=1, socket_timeout=1)


def get_session():
    with Session(engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]


class Product(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str
    description: str
    price_cents: int


SEED_PRODUCTS = [
    Product(id=1, name="Trail Backpack", description="A durable day pack for everyday adventures.", price_cents=4999),
    Product(id=2, name="Insulated Bottle", description="Keeps drinks cold on long walks.", price_cents=2499),
    Product(id=3, name="Compact Lantern", description="A small rechargeable camp lantern.", price_cents=3299),
]


def initialize_database() -> None:
    for attempt in range(30):
        try:
            SQLModel.metadata.create_all(engine)
            with Session(engine) as session:
                for product in SEED_PRODUCTS:
                    if session.get(Product, product.id) is None:
                        session.add(product)
                session.commit()
            return
        except Exception:
            if attempt == 29:
                raise
            logger.info("Waiting for catalog database (%s/30)", attempt + 1)
            time.sleep(2)


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_database()
    yield
    cache.close()


app = FastAPI(title="Catalog Service", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"status": "ok"}
    except Exception as exc:
        raise HTTPException(status_code=503, detail="catalog database is unavailable") from exc


@app.get("/products", response_model=list[Product])
def list_products(
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[Product]:
    try:
        cached = cache.get("catalog:products")
        if cached:
            return [Product.model_validate(item) for item in json.loads(cached)[:limit]]
    except RedisError:
        logger.info("Redis unavailable; serving products from PostgreSQL")
    products = list(session.exec(select(Product).order_by(Product.id).limit(limit)).all())
    try:
        cache.setex("catalog:products", 30, json.dumps([item.model_dump() for item in products]))
    except RedisError:
        pass
    return products


@app.get("/products/{product_id}", response_model=Product)
def get_product(product_id: int, session: SessionDep) -> Product:
    key = f"catalog:product:{product_id}"
    try:
        cached = cache.get(key)
        if cached:
            return Product.model_validate(json.loads(cached))
    except RedisError:
        logger.info("Redis unavailable; reading product from PostgreSQL")
    product = session.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="product not found")
    try:
        cache.setex(key, 30, product.model_dump_json())
    except RedisError:
        pass
    return product


