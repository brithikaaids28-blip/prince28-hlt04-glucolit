"""Display existing GlucoLit ingestion jobs."""

import asyncio

from sqlalchemy import select

from glucolit.db.models import IngestItem, IngestJob
from glucolit.db.session import AsyncSessionLocal


async def main():
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(IngestJob).order_by(IngestJob.created_at.desc()))
        jobs = result.scalars().all()

        if not jobs:
            print("No ingestion jobs found.")
            return

        for job in jobs:
            print("\nJob ID:", job.id)
            print("Requested:", job.requested)
            print("Created:", job.created_at)

            items_result = await session.execute(
                select(IngestItem.status, IngestItem.id)
                .where(IngestItem.job_id == job.id)
                .order_by(IngestItem.id)
            )

            items = items_result.all()
            print("Items:", len(items))

            for status, item_id in items:
                print(f"  Item {item_id}: {status}")


if __name__ == "__main__":
    asyncio.run(main())
