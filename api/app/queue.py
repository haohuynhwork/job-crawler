"""RabbitMQ topology and publishing for crawl tasks.

crawl.pages            work queue (durable quorum queue, persistent messages)
  └─ after 3 deliveries ──▶ crawl.dlx ──▶ crawl.pages.dead
"""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass

import aio_pika
from aio_pika.abc import AbstractChannel, AbstractRobustConnection

from .config import settings

PAGES = "crawl.pages"
DLX = "crawl.dlx"
DEAD = "crawl.pages.dead"


@dataclass
class PageTask:
    run_id: str
    source_id: str
    url: str
    kind: str  # "listing" (discover links) | "job" (extract + save)

    def encode(self) -> bytes:
        return json.dumps(asdict(self)).encode()

    @staticmethod
    def decode(b: bytes) -> PageTask:
        return PageTask(**json.loads(b))


async def connect() -> AbstractRobustConnection:
    return await aio_pika.connect_robust(settings().rabbitmq_url)


async def declare(ch: AbstractChannel) -> aio_pika.abc.AbstractQueue:
    dlx = await ch.declare_exchange(DLX, aio_pika.ExchangeType.FANOUT, durable=True)
    dead = await ch.declare_queue(DEAD, durable=True)
    await dead.bind(dlx)
    return await ch.declare_queue(
        PAGES,
        durable=True,
        arguments={
            "x-queue-type": "quorum",
            "x-delivery-limit": 3,
            "x-dead-letter-exchange": DLX,
        },
    )


async def publish(ch: AbstractChannel, task: PageTask) -> None:
    await ch.default_exchange.publish(
        aio_pika.Message(
            task.encode(),
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            content_type="application/json",
            message_id=str(uuid.uuid4()),
        ),
        routing_key=PAGES,
    )
