"""Crawl runs: start one, enqueue pages (deduped, capped), finish when drained."""

from __future__ import annotations

import uuid

from aio_pika.abc import AbstractChannel
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..db import CrawlRun, Source, mark_seen, now
from ..queue import PageTask, publish


async def start_run(s: AsyncSession, ch: AbstractChannel, source: Source) -> CrawlRun:
    run = CrawlRun(id=uuid.uuid4(), source_id=source.id, pending=0)
    s.add(run)
    await s.flush()
    await enqueue(s, ch, run.id, source.id, source.start_url, "listing")
    await s.commit()
    return run


async def enqueue(
    s: AsyncSession, ch: AbstractChannel, run_id: uuid.UUID, source_id: str, url: str, kind: str
) -> bool:
    """Queue a page once per run, within the page budget. Caller commits."""
    run = await s.get(CrawlRun, run_id, with_for_update=True)
    if run is None or run.pages_fetched + run.pending >= settings().max_pages_per_run:
        return False
    if not await mark_seen(s, run_id, url):
        return False
    run.pending += 1
    # publish after the DB knows about it; if publish fails the txn rolls back
    await publish(ch, PageTask(str(run_id), source_id, url, kind))
    return True


async def page_done(
    s: AsyncSession, run_id: uuid.UUID, *, fetched=0, blocked=0, found=0, new=0, error=0
) -> None:
    """Record one processed page; close the run when nothing is pending."""
    await s.execute(
        update(CrawlRun)
        .where(CrawlRun.id == run_id)
        .values(
            pending=CrawlRun.pending - 1,
            pages_fetched=CrawlRun.pages_fetched + fetched,
            pages_blocked=CrawlRun.pages_blocked + blocked,
            jobs_found=CrawlRun.jobs_found + found,
            jobs_new=CrawlRun.jobs_new + new,
            errors=CrawlRun.errors + error,
        )
    )
    run = await s.get(CrawlRun, run_id, populate_existing=True)
    if run and run.pending <= 0 and run.status == "running":
        run.status, run.finished_at = "done", now()
