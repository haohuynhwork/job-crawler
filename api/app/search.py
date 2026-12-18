"""OpenSearch: job index (Vietnamese-aware), filtered search with facets, CV matching."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from opensearchpy import AsyncOpenSearch, NotFoundError, RequestError

from .config import settings
from .crawler.normalize import detect_skills
from .db import Job

INDEX = "jobs-v1"

MAPPING = {
    "settings": {
        "number_of_shards": 1,
        "number_of_replicas": 0,
        "analysis": {
            "analyzer": {
                # folds diacritics, keeps the original token: "lương" matches "luong", exact ranks higher
                "vn": {"type": "custom", "tokenizer": "standard", "filter": ["lowercase", "vn_fold"]},
                "vn_prefix": {
                    "type": "custom",
                    "tokenizer": "standard",
                    "filter": ["lowercase", "vn_fold", "edge"],
                },
            },
            "filter": {
                "vn_fold": {"type": "asciifolding", "preserve_original": True},
                "edge": {"type": "edge_ngram", "min_gram": 2, "max_gram": 15},
            },
        },
    },
    "mappings": {
        "properties": {
            "title": {
                "type": "text",
                "analyzer": "vn",
                "fields": {"prefix": {"type": "text", "analyzer": "vn_prefix", "search_analyzer": "vn"}},
            },
            "company": {"type": "text", "analyzer": "vn", "fields": {"raw": {"type": "keyword"}}},
            "description": {"type": "text", "analyzer": "vn"},
            "skills": {"type": "keyword"},
            "city": {"type": "keyword"},
            "remote": {"type": "boolean"},
            "employment_type": {"type": "keyword"},
            "salary_min": {"type": "long"},
            "salary_max": {"type": "long"},
            "salary_negotiable": {"type": "boolean"},
            "source_id": {"type": "keyword"},
            "url": {"type": "keyword", "index": False},
            "posted_at": {"type": "date"},
            "first_seen_at": {"type": "date"},
        }
    },
}

client = AsyncOpenSearch(hosts=[settings().opensearch_url], timeout=10)


async def ensure_index() -> None:
    try:
        await client.indices.create(index=INDEX, body=MAPPING)
    except RequestError as e:
        if e.error != "resource_already_exists_exception":
            raise


def to_doc(j: Job) -> dict[str, Any]:
    return {
        "title": j.title,
        "company": j.company,
        "description": j.description,
        "skills": j.skills,
        "city": j.city,
        "remote": j.remote,
        "employment_type": j.employment_type,
        "salary_min": j.salary_min,
        "salary_max": j.salary_max,
        "salary_negotiable": j.salary_negotiable,
        "source_id": j.source_id,
        "url": j.url,
        "posted_at": j.posted_at.isoformat() if j.posted_at else None,
        "first_seen_at": j.first_seen_at.isoformat(),
    }


async def index_job(j: Job) -> None:
    await client.index(index=INDEX, id=str(j.id), body=to_doc(j))


@dataclass
class Query:
    q: str = ""
    city: str | None = None
    skills: list[str] = field(default_factory=list)
    remote: bool | None = None
    min_salary: int | None = None  # VND/month; matches jobs whose range reaches it
    sort: str = "relevance"  # relevance | newest | salary
    page: int = 1
    size: int = 20


def _filters(f: Query) -> list[dict]:
    out: list[dict] = []
    if f.city:
        out.append({"term": {"city": f.city}})
    for s in f.skills:
        out.append({"term": {"skills": s}})
    if f.remote is not None:
        out.append({"term": {"remote": f.remote}})
    if f.min_salary:
        out.append(
            {
                "bool": {
                    "should": [
                        {"range": {"salary_max": {"gte": f.min_salary}}},
                        {
                            "bool": {
                                "must_not": {"exists": {"field": "salary_max"}},
                                "filter": {"range": {"salary_min": {"gte": f.min_salary}}},
                            }
                        },
                    ],
                    "minimum_should_match": 1,
                }
            }
        )
    return out


async def search(f: Query) -> dict[str, Any]:
    must: dict = (
        {
            "multi_match": {
                "query": f.q,
                "fields": ["title^4", "title.prefix^2", "skills^3", "company^2", "description"],
                "fuzziness": "AUTO",
                "prefix_length": 1,
            }
        }
        if f.q.strip()
        else {"match_all": {}}
    )
    sort: list = {
        "newest": [{"posted_at": {"order": "desc", "missing": "_last"}}, "_score"],
        "salary": [{"salary_max": {"order": "desc", "missing": "_last"}}, "_score"],
    }.get(f.sort, ["_score", {"posted_at": {"order": "desc", "missing": "_last"}}])
    body = {
        "from": (max(f.page, 1) - 1) * f.size,
        "size": f.size,
        "track_total_hits": True,
        "query": {"bool": {"must": must, "filter": _filters(f)}},
        "sort": sort,
        "highlight": {
            "fields": {"title": {}, "description": {"fragment_size": 160, "number_of_fragments": 1}},
            "encoder": "html",  # escape page text; only our <mark> tags are markup
            "pre_tags": ["<mark>"],
            "post_tags": ["</mark>"],
        },
        "aggs": {
            "skills": {"terms": {"field": "skills", "size": 30}},
            "cities": {"terms": {"field": "city", "size": 10}},
            "remote": {"filter": {"term": {"remote": True}}},
        },
    }
    r = await client.search(index=INDEX, body=body)
    return {
        "total": r["hits"]["total"]["value"],
        "results": [
            {"id": h["_id"], **h["_source"], "score": h.get("_score"), "highlight": h.get("highlight", {})}
            for h in r["hits"]["hits"]
        ],
        "facets": {
            "skills": [
                {"value": b["key"], "count": b["doc_count"]} for b in r["aggregations"]["skills"]["buckets"]
            ],
            "cities": [
                {"value": b["key"], "count": b["doc_count"]} for b in r["aggregations"]["cities"]["buckets"]
            ],
            "remote": r["aggregations"]["remote"]["doc_count"],
        },
    }


async def match_cv(cv_text: str, size: int = 20) -> dict[str, Any]:
    """Rank jobs against a CV: skills overlap (dominant) + text similarity."""
    cv_skills = detect_skills(cv_text)
    should: list[dict] = [{"term": {"skills": {"value": s, "boost": 3}}} for s in cv_skills]
    should.append(
        {
            "more_like_this": {
                "fields": ["title", "description"],
                "like": cv_text[:20_000],
                "min_term_freq": 1,
                "min_doc_freq": 1,
                "max_query_terms": 40,
                "minimum_should_match": "10%",
            }
        }
    )
    r = await client.search(
        index=INDEX,
        body={
            "size": size,
            "query": {"bool": {"should": should, "minimum_should_match": 1}},
        },
    )
    hits = r["hits"]["hits"]
    top = max((h["_score"] or 0 for h in hits), default=1) or 1
    results = []
    for h in hits:
        job_skills = h["_source"].get("skills") or []
        matched = [s for s in job_skills if s in cv_skills]
        results.append(
            {
                "id": h["_id"],
                **h["_source"],
                "match": round(100 * (h["_score"] or 0) / top),
                "matched_skills": matched,
                "missing_skills": [s for s in job_skills if s not in cv_skills],
            }
        )
    return {"cv_skills": cv_skills, "results": results}


async def delete_index() -> None:
    try:
        await client.indices.delete(index=INDEX)
    except NotFoundError:
        pass
