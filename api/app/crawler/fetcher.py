"""Polite HTTP fetching: robots.txt rules, per-host delays, identifiable UA."""

from __future__ import annotations

import asyncio
import time
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx

from ..config import settings


class Blocked(Exception):
    """robots.txt disallows the URL."""


class Fetcher:
    def __init__(self, client: httpx.AsyncClient | None = None):
        s = settings()
        self.ua = s.user_agent
        self.min_delay = s.min_delay_seconds
        self.client = client or httpx.AsyncClient(
            headers={"User-Agent": self.ua, "Accept-Language": "vi,en;q=0.8"},
            timeout=s.request_timeout_seconds,
            follow_redirects=True,
        )
        self._robots: dict[str, RobotFileParser] = {}
        self._next_at: dict[str, float] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    async def _rules(self, origin: str) -> RobotFileParser:
        if origin not in self._robots:
            rp = RobotFileParser()
            try:
                r = await self.client.get(f"{origin}/robots.txt")
                # 4xx = no rules (allow all); 5xx/network = be safe, disallow all
                if r.status_code >= 500:
                    rp.parse(["User-agent: *", "Disallow: /"])
                else:
                    rp.parse(r.text.splitlines() if r.status_code == 200 else [])
            except httpx.HTTPError:
                rp.parse(["User-agent: *", "Disallow: /"])
            self._robots[origin] = rp
        return self._robots[origin]

    async def allowed(self, url: str) -> bool:
        u = urlparse(url)
        rp = await self._rules(f"{u.scheme}://{u.netloc}")
        return rp.can_fetch(self.ua, url)

    async def _wait_turn(self, origin: str) -> None:
        lock = self._locks.setdefault(origin, asyncio.Lock())
        async with lock:
            rp = self._robots.get(origin)
            delay = max(self.min_delay, float((rp and rp.crawl_delay(self.ua)) or 0))
            wait = self._next_at.get(origin, 0) - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
            self._next_at[origin] = time.monotonic() + delay

    async def get(self, url: str) -> str:
        if not await self.allowed(url):
            raise Blocked(url)
        u = urlparse(url)
        await self._wait_turn(f"{u.scheme}://{u.netloc}")
        r = await self.client.get(url)
        if r.status_code == 429:  # back off hard when asked to
            self._next_at[f"{u.scheme}://{u.netloc}"] = time.monotonic() + 60
        r.raise_for_status()
        return r.text

    async def aclose(self) -> None:
        await self.client.aclose()
