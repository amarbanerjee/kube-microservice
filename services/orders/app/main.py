from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timezone
from typing import Annotated, Any
from uuid import UUID, uuid4

import httpx
from aiokafka import AIOKafkaConsumer, AIOKafkaProducer
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field as PydanticField
from sqlalchemy import Column, String, text
from sqlalchemy.types import Text
from sqlmodel import Field, Session, SQLModel, create_engine, select
from services.database import get_database_connect_args, get_database_url

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("orders")
DATABASE_URL = get_database_url()
KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
CATALOG_URL = os.getenv("CATALOG_URL", "http://localhost:8001")
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    connect_args=get_database_connect_args(DATABASE_URL),
)
producer: AIOKafkaProducer | None = None


def get_session():
    with Session(engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]


class OrderItemInput(BaseModel):
    product_id: int = PydanticField(gt=0)
    quantity: int = PydanticField(ge=1, le=10)


class OrderCreate(BaseModel):
    items: list[OrderItemInput] = PydanticField(min_length=1, max_length=10)


class OrderLine(BaseModel):
    product_id: int
    name: str
    price_cents: int
    quantity: int


class OrderRead(BaseModel):
    id: UUID
    status: str
    items: list[OrderLine]
    created_at: datetime


class OrderRecord(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    status: str = Field(default="pending", index=True)
    items_json: str = Field(sa_column=Column(Text, nullable=False))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


def initialize_database() -> None:
    for attempt in range(30):
        try:
            SQLModel.metadata.create_all(engine)
            return
        except Exception:
            if attempt == 29:
                raise
            logger.info("Waiting for orders database (%s/30)", attempt + 1)
            time.sleep(2)


def to_order_read(record: OrderRecord) -> OrderRead:
    return OrderRead(
        id=record.id,
        status=record.status,
        items=[OrderLine.model_validate(item) for item in json.loads(record.items_json)],
        created_at=record.created_at,
    )


async def consume_reservation_results() -> None:
    while True:
        consumer: AIOKafkaConsumer | None = None
        try:
            consumer = AIOKafkaConsumer(
                "inventory.reservation-results",
                bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
                group_id="orders-service",
                value_deserializer=lambda value: json.loads(value.decode("utf-8")),
                auto_offset_reset="earliest",
                enable_auto_commit=False,
            )
            await consumer.start()
            async for message in consumer:
                payload: dict[str, Any] = message.value
                with Session(engine) as session:
                    record = session.get(OrderRecord, UUID(payload["order_id"]))
                    if record is not None and record.status == "pending":
                        record.status = "confirmed" if payload["succeeded"] else "rejected"
                        session.add(record)
                        session.commit()
                await consumer.commit()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Order status consumer failed; reconnecting")
            await asyncio.sleep(3)
        finally:
            if consumer is not None:
                with suppress(Exception):
                    await consumer.stop()


@asynccontextmanager
async def lifespan(_: FastAPI):
    global producer
    initialize_database()
    for attempt in range(30):
        try:
            producer = AIOKafkaProducer(
                bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
                value_serializer=lambda value: json.dumps(value).encode("utf-8"),
            )
            await producer.start()
            break
        except Exception:
            if attempt == 29:
                raise
            logger.info("Waiting for Kafka (%s/30)", attempt + 1)
            await asyncio.sleep(2)
    consumer_task = asyncio.create_task(consume_reservation_results())
    try:
        yield
    finally:
        consumer_task.cancel()
        with suppress(asyncio.CancelledError):
            await consumer_task
        if producer is not None:
            await producer.stop()
            producer = None


app = FastAPI(title="Orders Service", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.post("/orders", response_model=OrderRead, status_code=201)
async def create_order(request: OrderCreate) -> OrderRead:
    if producer is None:
        raise HTTPException(status_code=503, detail="order service is starting")
    lines: list[OrderLine] = []
    async with httpx.AsyncClient(timeout=5) as client:
        for requested in request.items:
            response = await client.get(f"{CATALOG_URL.rstrip('/')}/products/{requested.product_id}")
            if response.status_code == 404:
                raise HTTPException(status_code=400, detail=f"unknown product {requested.product_id}")
            if response.is_error:
                raise HTTPException(status_code=502, detail="catalog service is unavailable")
            product = response.json()
            lines.append(OrderLine(
                product_id=product["id"],
                name=product["name"],
                price_cents=product["price_cents"],
                quantity=requested.quantity,
            ))
    record = OrderRecord(items_json=json.dumps([item.model_dump() for item in lines]))
    with Session(engine) as session:
        session.add(record)
        session.commit()
        session.refresh(record)
    try:
        await producer.send_and_wait("orders.created", {
            "event_id": str(uuid4()),
            "order_id": str(record.id),
            "items": [{"product_id": item.product_id, "quantity": item.quantity} for item in lines],
        })
    except Exception as exc:
        logger.exception("Could not publish order-created event")
        raise HTTPException(status_code=503, detail="order saved but event publication failed") from exc
    return to_order_read(record)


@app.get("/orders", response_model=list[OrderRead])
def list_orders(session: SessionDep) -> list[OrderRead]:
    records = session.exec(select(OrderRecord).order_by(OrderRecord.created_at.desc()).limit(50)).all()
    return [to_order_read(record) for record in records]


@app.get("/orders/{order_id}", response_model=OrderRead)
def get_order(order_id: UUID, session: SessionDep) -> OrderRead:
    record = session.get(OrderRecord, order_id)
    if record is None:
        raise HTTPException(status_code=404, detail="order not found")
    return to_order_read(record)


