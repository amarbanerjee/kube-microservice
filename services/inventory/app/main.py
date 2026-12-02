from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from aiokafka import AIOKafkaConsumer, AIOKafkaProducer
from fastapi import FastAPI, HTTPException
from sqlalchemy import text
from sqlmodel import Field, Session, SQLModel, create_engine, select
from services.database import get_database_connect_args, get_database_url

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("inventory")
DATABASE_URL = get_database_url()
KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    connect_args=get_database_connect_args(DATABASE_URL),
)
producer: AIOKafkaProducer | None = None


class InventoryItem(SQLModel, table=True):
    product_id: int = Field(primary_key=True)
    available: int = Field(ge=0)


class ProcessedEvent(SQLModel, table=True):
    event_id: str = Field(primary_key=True)
    succeeded: bool
    processed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


SEED_STOCK = {1: 10, 2: 5, 3: 0}


def initialize_database() -> None:
    for attempt in range(30):
        try:
            SQLModel.metadata.create_all(engine)
            with Session(engine) as session:
                for product_id, available in SEED_STOCK.items():
                    if session.get(InventoryItem, product_id) is None:
                        session.add(InventoryItem(product_id=product_id, available=available))
                session.commit()
            return
        except Exception:
            if attempt == 29:
                raise
            logger.info("Waiting for inventory database (%s/30)", attempt + 1)
            time.sleep(2)


def reserve_once(event: dict[str, Any]) -> bool:
    event_id = str(event["event_id"])
    items = event["items"]
    with Session(engine) as session:
        previous = session.get(ProcessedEvent, event_id)
        if previous is not None:
            return previous.succeeded
        product_ids = sorted({int(item["product_id"]) for item in items})
        inventory = session.exec(
            select(InventoryItem).where(InventoryItem.product_id.in_(product_ids)).with_for_update()
        ).all()
        by_id = {row.product_id: row for row in inventory}
        succeeded = all(
            int(item["product_id"]) in by_id
            and by_id[int(item["product_id"])].available >= int(item["quantity"])
            for item in items
        )
        if succeeded:
            for item in items:
                by_id[int(item["product_id"])].available -= int(item["quantity"])
        session.add(ProcessedEvent(event_id=event_id, succeeded=succeeded))
        session.commit()
        return succeeded


async def consume_orders() -> None:
    while True:
        consumer: AIOKafkaConsumer | None = None
        try:
            consumer = AIOKafkaConsumer(
                "orders.created",
                bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
                group_id="inventory-service",
                value_deserializer=lambda value: json.loads(value.decode("utf-8")),
                auto_offset_reset="earliest",
                enable_auto_commit=False,
            )
            await consumer.start()
            async for message in consumer:
                event: dict[str, Any] = message.value
                succeeded = reserve_once(event)
                if producer is None:
                    raise RuntimeError("inventory producer is not ready")
                await producer.send_and_wait("inventory.reservation-results", {
                    "event_id": str(uuid4()),
                    "order_event_id": event["event_id"],
                    "order_id": event["order_id"],
                    "succeeded": succeeded,
                })
                await consumer.commit()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Inventory event consumer failed; reconnecting")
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
    consumer_task = asyncio.create_task(consume_orders())
    try:
        yield
    finally:
        consumer_task.cancel()
        with suppress(asyncio.CancelledError):
            await consumer_task
        if producer is not None:
            await producer.stop()
            producer = None


app = FastAPI(title="Inventory Service", version="0.1.0", lifespan=lifespan)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.get("/inventory")
def list_inventory() -> list[dict[str, int]]:
    with Session(engine) as session:
        rows = session.exec(select(InventoryItem).order_by(InventoryItem.product_id)).all()
        return [{"product_id": row.product_id, "available": row.available} for row in rows]
