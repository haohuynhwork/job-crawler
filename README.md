# Job Crawler

Crawls job boards, normalizes the posts (Vietnamese salaries, skills, cities) and makes them
searchable — with accent-insensitive search and "match my CV".

**FastAPI · RabbitMQ · OpenSearch · PostgreSQL · React + TanStack Router/Query · Tailwind + shadcn/ui**

## How it works

```
                 POST /api/sources/:id/crawl
 web (React) ─────────────▶ FastAPI ──▶ crawl_runs (Postgres)
   │                           │  └──▶ RabbitMQ  crawl.pages  ◀───────────────┐
   │ GET /api/jobs (search)    │                    │                          │ new links
   │ POST /api/match (CV)      │                    ▼                          │ (deduped per run,
   │                           │              worker × N ── robots.txt ✓ ──▶ site
   │                           │                    │      per-host delay        │
   │                           │                    │                            │
   │                           │   listing page ────┴── discover job + next links┘
   │                           │   job page ──▶ JSON-LD JobPosting → normalize
   │                           │                    ├──▶ upsert jobs (Postgres, by URL)
   │◀──────────────────────────┴──── OpenSearch ◀───┘ index (Vietnamese-folded)
```

| Piece | Role | Why |
|---|---|---|
| **FastAPI** | REST API, CV upload (PDF/text), serves the demo board | async, typed, OpenAPI docs at `/docs` |
| **RabbitMQ** | `crawl.pages` work queue | one page → one worker, acks, retries (`x-delivery-limit: 3`), dead-letter queue `crawl.pages.dead`; scale by starting more workers |
| **OpenSearch** | search, facets, CV matching | `asciifolding` so “ky su” finds “kỹ sư”, fuzzy typos, prefix matching, skill/city facets, `more_like_this` for CVs |
| **PostgreSQL** | source of truth: sources, jobs, crawl runs | OpenSearch is a projection — `make reindex` rebuilds it |
| **TanStack Router + Query** | web app | type-safe routes; all search filters live in the URL (shareable); queries cached, runs poll while crawling |

### Crawling politely

- **Structured data, not scraping layouts.** Jobs come from [schema.org `JobPosting`](https://schema.org/JobPosting)
  JSON-LD, which boards publish for Google Jobs. One extractor works across sites, and breaks far less than CSS selectors.
- **robots.txt is checked before every page** (an unreachable robots.txt counts as "disallow all"), and `Crawl-delay` is honoured.
- **Per-host rate limit** (`MIN_DELAY_SECONDS`, default 2s), back-off on HTTP 429, a page budget per run, and an
  identifiable `USER_AGENT` — set it to a URL where site owners can reach you.
- Only follows same-host links that match the source's regex patterns.
- **Only add sources whose terms of service allow crawling.** The built-in `demo` source is an offline fixture board
  (`api/fixtures/demo-board`) served by the API itself, so everything works without touching real sites.

### Normalization (Vietnam-aware)

| Input | Normalized |
|---|---|
| `15 - 25 triệu`, `15tr - 25tr` | 15,000,000 – 25,000,000 VND / month |
| `Up to 30tr`, `Tới 30 triệu` | max 30,000,000 |
| `Từ 20 triệu` | min 20,000,000 |
| `20.000.000 VND`, `20,000,000` | 20,000,000 |
| `$1,500 - $2,500`, `2000 USD` | converted to VND (rough rate, for filtering) |
| `Thỏa thuận`, `Competitive` | negotiable |
| JSON-LD `baseSalary` per YEAR/MONTH/HOUR | monthly VND |
| `TP. Hồ Chí Minh`, `HCM`, `Sài Gòn` | Ho Chi Minh |
| `Golang`, `k8s`, `Postgres`, `ReactJS` | Go, Kubernetes, PostgreSQL, React |

Short ambiguous skills (“go”, “node”, “swift”, “rust”) only count in list context (`Go, Rust` / `(Node)`), so
“let's go” in prose doesn't add Go.

## Run it

Needs Docker, [uv](https://docs.astral.sh/uv/), Node + pnpm.

```bash
make setup     # .env, uv + pnpm deps, Postgres/RabbitMQ/OpenSearch
make api       # terminal 1 → http://localhost:8000/docs
make worker    # terminal 2 (start more for parallel crawling)
make web       # terminal 3 → http://localhost:5174
```

Open **Sources → Crawl now** on the demo board (or `make crawl source=demo`): 15 pages, 12 jobs in ~3 s.
Then search (“ky su”, “golang”, “devloper” with a typo), filter by city/skills/salary, or try **Match my CV**.

UIs: RabbitMQ http://localhost:15674 (jobs / jobs) · OpenSearch Dashboards `make tools` → http://localhost:5603.

`make` lists every target.

## API

| Method | Path | |
|---|---|---|
| `GET` | `/api/jobs?q=&city=&skills=&remote=&min_salary=&sort=&page=` | search + facets + highlights |
| `GET` | `/api/jobs/:id` | job detail |
| `POST` | `/api/match` | multipart `text` and/or `file` (PDF/txt) → ranked jobs, matched & missing skills |
| `GET` | `/api/sources` | sources with their last crawl run |
| `POST` | `/api/sources` | add a source `{id, name, start_url, job_link_pattern, listing_link_pattern?}` |
| `POST` | `/api/sources/:id/crawl` | start a crawl (409 if one is running) |
| `GET` | `/api/runs` | recent crawl runs with page/job counters |

## Layout

```
api/
  app/main.py            FastAPI routes
  app/worker.py          RabbitMQ consumer: fetch → extract → upsert → index
  app/crawler/
    fetcher.py           robots.txt, per-host delays, 429 back-off
    extract.py           JSON-LD JobPosting extraction, link discovery
    normalize.py         salaries, skills, cities, diacritic folding
    runs.py              crawl runs: dedupe, page budget, completion
  app/search.py          OpenSearch mapping, search + facets, CV matching
  app/db.py              SQLAlchemy models, idempotent upsert by URL
  fixtures/              offline demo job board + its generator
  tests/                 normalization + extraction tests (29)
web/
  src/routes/            index (search) · jobs.$id · match · sources
  src/lib/api.ts         typed API client + formatting
compose.yaml             Postgres :5447 · RabbitMQ :5674/15674 · OpenSearch :9202
```

## Design notes & trade-offs

- **At-least-once.** Messages are acked after the page is processed; upserts by URL and index-by-id are
  idempotent, so redeliveries are harmless. A page failing 3 times is dead-lettered.
- **Dedupe per run** with a `crawl_seen (run_id, url)` primary key, so concurrent workers never queue a URL twice.
- **Run completion** uses a `pending` counter (incremented on enqueue, decremented per page), so runs close
  themselves without a coordinator. Known gap: a dead-lettered page never decrements it, leaving the run
  "running" — a timeout sweep would fix that.
- **Publish-then-commit.** A page is published to RabbitMQ inside the DB transaction that marks it seen; if the
  commit then fails, a stray message may arrive. The transactional-outbox pattern would make this exact.
- **Schema** is created with `create_all` for simplicity; use Alembic migrations before production.

## Ideas

- Scheduled crawls (APScheduler / cron) and "new jobs for my saved search" email alerts
- Embeddings (vector search) on top of `more_like_this` for semantic CV matching
- Salary insights per skill/city from the aggregated data
- Company pages, de-duplication of the same job posted on several boards
