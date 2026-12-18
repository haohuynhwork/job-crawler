"""FastAPI app: search, job detail, CV matching, sources and crawl runs.

uv run uvicorn app.main:app --reload --port 8000
"""

from __future__ import annotations

import io
import re
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, HttpUrl, field_validator
from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from . import queue, search
from .config import settings
from .crawler.runs import start_run
from .db import CrawlRun, Session, Source, create_schema, get_job

DEMO_BOARD = Path(__file__).parent.parent / "fixtures" / "demo-board"


async def seed_demo_source() -> None:
    base = settings().public_base_url.rstrip("/")
    async with Session.begin() as s:
        if await s.get(Source, "demo") is None:
            s.add(
                Source(
                    id="demo",
                    name="ViecLam Demo Board (offline fixture)",
                    start_url=f"{base}/demo-board/",
                    job_link_pattern=r"/demo-board/jobs/\d+\.html$",
                    listing_link_pattern=r"/demo-board/page-\d+\.html$",
                )
            )


@asynccontextmanager
async def lifespan(app: FastAPI):
    await create_schema()
    await seed_demo_source()
    await search.ensure_index()
    app.state.rabbit = await queue.connect()
    app.state.channel = await app.state.rabbit.channel()
    await queue.declare(app.state.channel)
    yield
    await app.state.rabbit.close()
    await search.client.close()


app = FastAPI(title="Job Crawler API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=[settings().web_origin], allow_methods=["*"], allow_headers=["*"]
)
# The demo job board the "demo" source crawls (served by this API, see seed_demo_source)
app.mount("/demo-board", StaticFiles(directory=DEMO_BOARD, html=True), name="demo-board")


@app.get("/robots.txt", response_class=PlainTextResponse, include_in_schema=False)
async def robots() -> str:
    # The crawler honours this like any site's: the demo board is allowed, the API is not.
    return "User-agent: *\nAllow: /demo-board/\nDisallow: /api/\n"


async def db():
    async with Session() as s:
        yield s


DB = Annotated[AsyncSession, Depends(db)]


@app.get("/api/health")
async def health() -> dict:
    return {"ok": True}


# ---- jobs ----


@app.get("/api/jobs")
async def list_jobs(
    q: str = "",
    city: str | None = None,
    skills: Annotated[list[str], Query()] = [],  # noqa: B006 — FastAPI copies defaults
    remote: bool | None = None,
    min_salary: Annotated[int | None, Query(ge=0, description="VND / month")] = None,
    sort: Literal["relevance", "newest", "salary"] = "relevance",
    page: Annotated[int, Query(ge=1, le=100)] = 1,
    size: Annotated[int, Query(ge=1, le=50)] = 20,
) -> dict:
    return await search.search(search.Query(q, city, skills, remote, min_salary, sort, page, size))


@app.get("/api/jobs/{job_id}")
async def job_detail(job_id: uuid.UUID, s: DB) -> dict:
    j = await get_job(s, job_id)
    if j is None:
        raise HTTPException(404, "job not found")
    return {
        "id": str(j.id),
        **search.to_doc(j),
        "external_id": j.external_id,
        "valid_through": j.valid_through,
        "last_seen_at": j.last_seen_at,
    }


# ---- CV matching ----

MAX_CV_BYTES = 5 * 1024 * 1024


@app.post("/api/match")
async def match(text: Annotated[str, Form()] = "", file: Annotated[UploadFile | None, File()] = None) -> dict:
    """Match jobs to a CV: paste text, or upload a PDF / .txt."""
    if file is not None:
        data = await file.read(MAX_CV_BYTES + 1)
        if len(data) > MAX_CV_BYTES:
            raise HTTPException(413, "CV must be 5 MB or smaller")
        if file.filename and file.filename.lower().endswith(".pdf") or data[:4] == b"%PDF":
            try:
                text += "\n" + "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(data)).pages)
            except Exception as e:
                raise HTTPException(400, "could not read that PDF") from e
        else:
            text += "\n" + data.decode("utf-8", errors="ignore")
    if len(text.strip()) < 20:
        raise HTTPException(400, "paste or upload a CV (at least a few lines)")
    return await search.match_cv(text)


# ---- sources & crawls ----


class SourceIn(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9-]{2,64}$", description="slug")
    name: str = Field(min_length=2, max_length=200)
    start_url: HttpUrl
    job_link_pattern: str = Field(description="regex on the URL path of job pages")
    listing_link_pattern: str | None = Field(None, description="regex on the URL path of next listing pages")

    @field_validator("job_link_pattern", "listing_link_pattern")
    @classmethod
    def valid_regex(cls, v: str | None) -> str | None:
        if v is not None:
            try:
                re.compile(v)
            except re.error as e:
                raise ValueError(f"invalid regex: {e}") from e
        return v


def run_dict(r: CrawlRun) -> dict:
    return {
        k: getattr(r, k)
        for k in (
            "id",
            "source_id",
            "status",
            "pending",
            "pages_fetched",
            "pages_blocked",
            "jobs_found",
            "jobs_new",
            "errors",
            "started_at",
            "finished_at",
        )
    }


@app.get("/api/sources")
async def list_sources(s: DB) -> list[dict]:
    sources = (await s.scalars(select(Source).order_by(Source.created_at))).all()
    out = []
    for src in sources:
        last = await s.scalar(
            select(CrawlRun).where(CrawlRun.source_id == src.id).order_by(CrawlRun.started_at.desc()).limit(1)
        )
        out.append(
            {
                "id": src.id,
                "name": src.name,
                "start_url": src.start_url,
                "enabled": src.enabled,
                "job_link_pattern": src.job_link_pattern,
                "listing_link_pattern": src.listing_link_pattern,
                "last_run": run_dict(last) if last else None,
            }
        )
    return out


@app.post("/api/sources", status_code=201)
async def add_source(body: SourceIn, s: DB) -> dict:
    if await s.get(Source, body.id):
        raise HTTPException(409, "a source with this id exists")
    s.add(
        Source(
            id=body.id,
            name=body.name,
            start_url=str(body.start_url),
            job_link_pattern=body.job_link_pattern,
            listing_link_pattern=body.listing_link_pattern,
        )
    )
    await s.commit()
    return {"id": body.id}


@app.post("/api/sources/{source_id}/crawl", status_code=202)
async def crawl(source_id: str, s: DB) -> dict:
    src = await s.get(Source, source_id)
    if src is None:
        raise HTTPException(404, "source not found")
    running = await s.scalar(
        select(CrawlRun).where(CrawlRun.source_id == source_id, CrawlRun.status == "running")
    )
    if running:
        raise HTTPException(409, "a crawl of this source is already running")
    run = await start_run(s, app.state.channel, src)
    return run_dict(run)


@app.get("/api/runs")
async def runs(s: DB, limit: Annotated[int, Query(ge=1, le=100)] = 20) -> list[dict]:
    rs = (await s.scalars(select(CrawlRun).order_by(CrawlRun.started_at.desc()).limit(limit))).all()
    return [run_dict(r) for r in rs]
