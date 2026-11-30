"""Chunk parsed GlucoLit documents and store chunks in the database."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from glucolit.config import get_settings  # noqa: E402
from glucolit.db.chunks import ChunkRepository  # noqa: E402
from glucolit.db.session import AsyncSessionLocal, engine  # noqa: E402
from glucolit.ingest.chunk import chunk_pages  # noqa: E402


async def main() -> None:
    parser = argparse.ArgumentParser(description="Chunk parsed GlucoLit research documents.")
    parser.add_argument(
        "--strategy",
        choices=("structure", "fixed"),
        default="structure",
        help="Chunking strategy to use (default: structure).",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Maximum documents to process (0 means all).",
    )
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="Replace existing chunks for the selected strategy.",
    )

    args = parser.parse_args()

    if args.limit < 0:
        parser.error("--limit cannot be negative")

    settings = get_settings()
    processed = 0
    total_chunks = 0
    skipped = 0

    try:
        async with AsyncSessionLocal() as session:
            repository = ChunkRepository(session)
            documents = await repository.todo(
                args.strategy,
                rebuild=args.rebuild,
            )

            if args.limit:
                documents = documents[: args.limit]

            print(f"Strategy: {args.strategy}")
            print(f"Documents selected: {len(documents)}")

            if not documents:
                print("Nothing to do.")
                return

            for number, document in enumerate(documents, start=1):
                pages = await repository.pages(document.id)

                if not pages:
                    skipped += 1
                    print(f"[{number}/{len(documents)}] SKIPPED: {document.title} (no pages)")
                    continue

                pieces = chunk_pages(
                    pages,
                    args.strategy,
                    settings.chunk_tokens,
                    settings.chunk_overlap,
                )

                count = await repository.replace(
                    document,
                    args.strategy,
                    pieces,
                )

                processed += 1
                total_chunks += count

                print(f"[{number}/{len(documents)}] OK: {document.title} ({count} chunks)")

    finally:
        await engine.dispose()

    print("\nChunking summary")
    print(f"Strategy: {args.strategy}")
    print(f"Processed: {processed}")
    print(f"Chunks stored: {total_chunks}")
    print(f"Skipped: {skipped}")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nChunking interrupted.")
        raise SystemExit(130) from None
