"""Rebuild the OpenSearch index from Postgres (the source of truth).

uv run python -m app.reindex
"""

import asyncio

from . import search
from .db import Session, all_jobs


async def main() -> None:
    await search.delete_index()
    await search.ensure_index()
    async with Session() as s:
        jobs = await all_jobs(s)
    for j in jobs:
        await search.index_job(j)
    await search.client.indices.refresh(index=search.INDEX)
    await search.client.close()
    print(f"reindexed {len(jobs)} jobs")


if __name__ == "__main__":
    asyncio.run(main())
