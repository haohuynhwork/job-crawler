"""Extract jobs from HTML via schema.org JobPosting JSON-LD, and discover links.

Most job boards embed JobPosting structured data for Google Jobs, so one
extractor works across sites without brittle per-site CSS selectors.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import urldefrag, urljoin, urlparse

from selectolax.lexbor import LexborHTMLParser as HTMLParser

from .normalize import clean_html, detect_skills, normalize_city, salary_from_jsonld


@dataclass
class JobData:
    url: str
    title: str
    company: str
    description: str
    city: str | None = None
    remote: bool = False
    employment_type: str | None = None
    salary_min: int | None = None
    salary_max: int | None = None
    salary_negotiable: bool = False
    skills: list[str] = field(default_factory=list)
    posted_at: datetime | None = None
    valid_through: datetime | None = None
    external_id: str | None = None


def _iter_nodes(data: object):
    """Yield dicts from a JSON-LD blob: object, list, or {"@graph": [...]}."""
    if isinstance(data, list):
        for d in data:
            yield from _iter_nodes(d)
    elif isinstance(data, dict):
        yield data
        if "@graph" in data:
            yield from _iter_nodes(data["@graph"])


def _is_job(node: dict) -> bool:
    t = node.get("@type")
    return t == "JobPosting" or (isinstance(t, list) and "JobPosting" in t)


def _text(v: object) -> str:
    if isinstance(v, dict):
        return str(v.get("name") or v.get("@id") or "")
    if isinstance(v, list):
        return ", ".join(_text(x) for x in v if x)
    return str(v or "").strip()


def _date(v: object) -> datetime | None:
    if not v:
        return None
    s = str(v).strip().replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        try:
            return datetime.fromisoformat(s[:10])
        except ValueError:
            return None


def _location(node: dict) -> tuple[str | None, bool]:
    remote = str(node.get("jobLocationType", "")).upper() == "TELECOMMUTE"
    locs = node.get("jobLocation") or []
    if isinstance(locs, dict):
        locs = [locs]
    for loc in locs:
        addr = loc.get("address", {}) if isinstance(loc, dict) else {}
        if isinstance(addr, str):
            return normalize_city(addr), remote
        city = addr.get("addressLocality") or addr.get("addressRegion")
        if city:
            return normalize_city(city), remote
    return None, remote


def extract_jobs(html: str, page_url: str) -> list[JobData]:
    tree = HTMLParser(html)
    jobs: list[JobData] = []
    for script in tree.css('script[type="application/ld+json"]'):
        raw = (script.text() or "").strip()
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            # some sites emit trailing commas / control chars; try a light repair
            try:
                data = json.loads(re.sub(r",\s*([}\]])", r"\1", raw.replace("\n", " ")))
            except json.JSONDecodeError:
                continue
        for node in _iter_nodes(data):
            if not _is_job(node):
                continue
            title = _text(node.get("title"))
            company = _text(node.get("hiringOrganization"))
            if not title or not company:
                continue
            desc = clean_html(str(node.get("description", "")))
            city, remote = _location(node)
            sal = salary_from_jsonld(node.get("baseSalary"))
            ident = node.get("identifier")
            skills_text = " ".join(filter(None, [title, desc, _text(node.get("skills"))]))
            jobs.append(
                JobData(
                    url=urldefrag(urljoin(page_url, str(node.get("url") or page_url)))[0],
                    title=title,
                    company=company,
                    description=desc,
                    city=city,
                    remote=remote,
                    employment_type=_text(node.get("employmentType")) or None,
                    salary_min=sal.min_vnd,
                    salary_max=sal.max_vnd,
                    salary_negotiable=sal.negotiable,
                    skills=detect_skills(skills_text),
                    posted_at=_date(node.get("datePosted")),
                    valid_through=_date(node.get("validThrough")),
                    external_id=_text(ident.get("value") if isinstance(ident, dict) else ident) or None,
                )
            )
    return jobs


def discover_links(html: str, page_url: str, pattern: str) -> list[str]:
    """Same-host links on a listing page whose path matches `pattern` (regex)."""
    host = urlparse(page_url).netloc
    rx = re.compile(pattern)
    seen: dict[str, None] = {}
    for a in HTMLParser(html).css("a[href]"):
        href = urldefrag(urljoin(page_url, a.attributes.get("href") or ""))[0]
        u = urlparse(href)
        if u.scheme in ("http", "https") and u.netloc == host and rx.search(u.path):
            seen.setdefault(href)
    return list(seen)
