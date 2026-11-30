"""Generate a Markdown report of GlucoLit ingestion statistics."""

import asyncio
from datetime import datetime
from pathlib import Path

from sqlalchemy import func, select

from glucolit.db.models import (
    Document,
    IngestItem,
    IngestJob,
    LlmCall,
    Page,
    ParseFailure,
)
from glucolit.db.session import AsyncSessionLocal


async def generate_report() -> None:
    async with AsyncSessionLocal() as session:
        jobs = await session.scalar(select(func.count(IngestJob.id))) or 0

        requested = (
            await session.scalar(select(func.coalesce(func.sum(IngestJob.requested), 0))) or 0
        )

        status_rows = (
            await session.execute(
                select(IngestItem.status, func.count(IngestItem.id)).group_by(IngestItem.status)
            )
        ).all()
        statuses = {status: count for status, count in status_rows}

        documents = (
            await session.scalar(select(func.count(func.distinct(Document.external_id)))) or 0
        )

        pages = await session.scalar(select(func.count(Page.id))) or 0

        parse_failures = await session.scalar(select(func.count(ParseFailure.id))) or 0

        llm_calls = await session.scalar(select(func.count(LlmCall.request_id))) or 0

        tokens_in = await session.scalar(select(func.coalesce(func.sum(LlmCall.tokens_in), 0))) or 0

        tokens_out = (
            await session.scalar(select(func.coalesce(func.sum(LlmCall.tokens_out), 0))) or 0
        )

        latency_ms = (
            await session.scalar(select(func.coalesce(func.sum(LlmCall.latency_ms), 0))) or 0
        )

    done = statuses.get("done", 0)
    failed = statuses.get("failed", 0)
    queued = statuses.get("queued", 0)
    processing = statuses.get("processing", 0)
    skipped = statuses.get("skipped", 0)

    report = f"""# GlucoLit Ingestion Report

Generated: {datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")}

## Job Summary

- Total ingestion jobs: {jobs}
- Total requested items across jobs: {requested}
- Completed items: {done}
- Failed items: {failed}
- Queued items: {queued}
- Processing items: {processing}
- Skipped items: {skipped}

Note: The current worker does not implement a skipped status.
The skipped count is shown only if such records exist.

## Document Statistics

- Distinct documents stored: {documents}
- Total pages stored: {pages}
- Parse failure records: {parse_failures}

Note: Parse failure records represent failed source-file parsing,
not necessarily individual failed pages.

## LLM Usage

- Recorded LLM calls: {llm_calls}
- Input tokens: {tokens_in}
- Output tokens: {tokens_out}
- Total tokens: {tokens_in + tokens_out}
- Recorded LLM latency: {latency_ms / 60000:.2f} minutes

Note: LLM statistics include all recorded calls, not only ingestion calls.
Recorded LLM latency is not the same as total worker processing time.

## Status

This report summarizes the ingestion and database statistics
available at the time it was generated.
"""

    output = Path("docs/INGEST_REPORT.md")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(report, encoding="utf-8")

    print(f"Report created: {output}")
    print(report)


if __name__ == "__main__":
    asyncio.run(generate_report())
