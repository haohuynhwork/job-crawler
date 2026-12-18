"""Crawl worker: consumes crawl.pages from RabbitMQ.

    listing page → save any JobPostings on it, queue job links + next listings
    job page     → extract JobPosting(s) → upsert Postgres → index OpenSearch

Run several (`make worker` in more terminals) to crawl different hosts in
parallel; the per-host delay is enforced per process.

    uv run python -m app.worker
"""

from __future__ import annotations

import asyncio
import logging
import signal
import uuid

import httpx
from aio_pika.abc import AbstractIncomingMessage

from . import queue, search
from .config import settings
from .crawler.extract import discover_links, extract_jobs
from .crawler.fetcher import Blocked, Fetcher
from .crawler.runs import enqueue, page_done
from .db import Session, Source, create_schema, upsert_job

log = logging.getLogger("worker")


async def handle(task: queue.PageTask, fetcher: Fetcher, ch) -> None:
    run_id = uuid.UUID(task.run_id)
    try:
        html = await fetcher.get(task.url)
    except Blocked:
        log.info("robots.txt disallows %s", task.url)
        async with Session.begin() as s:
            await page_done(s, run_id, blocked=1)
        return
    except httpx.HTTPError as e:
        log.warning("fetch %s: %s", task.url, e)
        async with Session.begin() as s:
            await page_done(s, run_id, error=1)
        return

    jobs = extract_jobs(html, task.url)
    async with Session.begin() as s:
        source = await s.get(Source, task.source_id)
        if source is None:
            await page_done(s, run_id, error=1)
            return
        saved, new = [], 0
        for j in jobs:
            row, is_new = await upsert_job(s, source.id, j)
            saved.append(row)
            new += is_new
        if task.kind == "listing":
            for url in discover_links(html, task.url, source.job_link_pattern):
                await enqueue(s, ch, run_id, source.id, url, "job")
            if source.listing_link_pattern:
                for url in discover_links(html, task.url, source.listing_link_pattern):
                    await enqueue(s, ch, run_id, source.id, url, "listing")
        await page_done(s, run_id, fetched=1, found=len(jobs), new=new)

    # index after commit: search must never show a job Postgres doesn't have
    for row in saved:
        try:
            await search.index_job(row)
        except Exception:  # search is a projection; `make reindex` repairs it
            log.exception("index %s", row.url)
    log.info("%s %s → %d job(s), %d new", task.kind, task.url, len(jobs), new)


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    await create_schema()
    await search.ensure_index()
    conn = await queue.connect()
    fetcher = Fetcher()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)

    async with conn:
        consume_ch = await conn.channel()
        await consume_ch.set_qos(prefetch_count=settings().worker_concurrency)
        q = await queue.declare(consume_ch)
        publish_ch = await conn.channel()

        async def on_message(msg: AbstractIncomingMessage) -> None:
            # requeue on unexpected errors; the delivery limit dead-letters poison messages
            async with msg.process(requeue=True):
                await handle(queue.PageTask.decode(msg.body), fetcher, publish_ch)

        tag = await q.consume(on_message)
        log.info(
            "worker ready: %d concurrent pages, %.1fs min delay per host",
            settings().worker_concurrency,
            settings().min_delay_seconds,
        )
        await stop.wait()
        await q.cancel(tag)
    await fetcher.aclose()


if __name__ == "__main__":
    asyncio.run(main())
