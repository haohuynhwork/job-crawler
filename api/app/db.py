"""Postgres models (SQLAlchemy 2, async). Postgres is the source of truth;
OpenSearch is a projection rebuilt by `python -m app.reindex`."""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    ARRAY,
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    select,
    text,
)
from sqlalchemy.dialects.postgresql import UUID, insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from .config import settings
from .crawler.extract import JobData


class Base(DeclarativeBase):
    pass


def now() -> datetime:
    return datetime.now(UTC)


class Source(Base):
    """A site to crawl: start page + regexes for job and next-listing links."""

    __tablename__ = "sources"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # slug
    name: Mapped[str] = mapped_column(String(200))
    start_url: Mapped[str] = mapped_column(Text)
    job_link_pattern: Mapped[str] = mapped_column(Text)
    listing_link_pattern: Mapped[str | None] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_id: Mapped[str] = mapped_column(ForeignKey("sources.id", ondelete="CASCADE"), index=True)
    url: Mapped[str] = mapped_column(Text, unique=True)
    external_id: Mapped[str | None] = mapped_column(String(200))
    title: Mapped[str] = mapped_column(Text)
    company: Mapped[str] = mapped_column(Text, index=True)
    description: Mapped[str] = mapped_column(Text)
    city: Mapped[str | None] = mapped_column(String(100), index=True)
    remote: Mapped[bool] = mapped_column(Boolean, default=False)
    employment_type: Mapped[str | None] = mapped_column(String(50))
    salary_min: Mapped[int | None] = mapped_column(BigInteger)
    salary_max: Mapped[int | None] = mapped_column(BigInteger)
    salary_negotiable: Mapped[bool] = mapped_column(Boolean, default=False)
    skills: Mapped[list[str]] = mapped_column(ARRAY(String(50)), default=list)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    valid_through: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    content_hash: Mapped[str] = mapped_column(String(64))
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class CrawlRun(Base):
    __tablename__ = "crawl_runs"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_id: Mapped[str] = mapped_column(ForeignKey("sources.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="running")  # running | done | failed
    pending: Mapped[int] = mapped_column(Integer, default=0)  # queued pages not processed yet
    pages_fetched: Mapped[int] = mapped_column(Integer, default=0)
    pages_blocked: Mapped[int] = mapped_column(Integer, default=0)
    jobs_found: Mapped[int] = mapped_column(Integer, default=0)
    jobs_new: Mapped[int] = mapped_column(Integer, default=0)
    errors: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CrawlSeen(Base):
    """URLs already queued in a run (dedupe across concurrent workers)."""

    __tablename__ = "crawl_seen"
    run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("crawl_runs.id", ondelete="CASCADE"), primary_key=True
    )
    url: Mapped[str] = mapped_column(Text, primary_key=True)
    __table_args__ = (UniqueConstraint("run_id", "url"),)


engine = create_async_engine(settings().database_url, pool_pre_ping=True)
Session = async_sessionmaker(engine, expire_on_commit=False)


async def create_schema() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


def content_hash(j: JobData) -> str:
    key = "|".join(map(str, (j.title, j.company, j.description, j.city, j.salary_min, j.salary_max)))
    return hashlib.sha256(key.encode()).hexdigest()


async def upsert_job(s: AsyncSession, source_id: str, j: JobData) -> tuple[Job, bool]:
    """Insert or refresh a job by URL. Returns (job, is_new)."""
    values = {
        "source_id": source_id,
        "url": j.url,
        "external_id": j.external_id,
        "title": j.title,
        "company": j.company,
        "description": j.description,
        "city": j.city,
        "remote": j.remote,
        "employment_type": j.employment_type,
        "salary_min": j.salary_min,
        "salary_max": j.salary_max,
        "salary_negotiable": j.salary_negotiable,
        "skills": j.skills,
        "posted_at": j.posted_at,
        "valid_through": j.valid_through,
        "content_hash": content_hash(j),
        "last_seen_at": now(),
    }
    stmt = insert(Job).values(id=uuid.uuid4(), first_seen_at=now(), **values)
    stmt = stmt.on_conflict_do_update(index_elements=[Job.url], set_=values).returning(
        Job,
        text("(xmax = 0) AS inserted"),  # xmax = 0 ⇔ the row was inserted, not updated
    )
    row = (await s.execute(stmt)).one()
    return row[0], bool(row[1])


async def mark_seen(s: AsyncSession, run_id: uuid.UUID, url: str) -> bool:
    """True if the URL was not queued in this run yet."""
    stmt = insert(CrawlSeen).values(run_id=run_id, url=url).on_conflict_do_nothing()
    return (await s.execute(stmt)).rowcount == 1


async def get_job(s: AsyncSession, job_id: uuid.UUID) -> Job | None:
    return await s.get(Job, job_id)


async def all_jobs(s: AsyncSession) -> list[Job]:
    return list((await s.scalars(select(Job))).all())


async def count_jobs(s: AsyncSession) -> int:
    return (await s.scalar(select(func.count()).select_from(Job))) or 0
