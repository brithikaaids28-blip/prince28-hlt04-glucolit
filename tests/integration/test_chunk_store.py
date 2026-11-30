"""Integration tests for PostgreSQL chunk storage."""

import hashlib

import pytest
from sqlalchemy import select

from glucolit.db.chunks import ChunkRepository
from glucolit.db.models import Chunk, Document, Page
from glucolit.db.session import make_engine, make_sessionmaker
from glucolit.ingest.chunk import chunk_pages


@pytest.fixture
def sample_pages():
    return [
        (
            1,
            "# Introduction\n\n"
            + "Diabetes research examines glucose control and patient outcomes. " * 15,
            ["Introduction"],
        ),
        (
            2,
            "# Results\n\n" + "The study found improvements in glycaemic control. " * 15,
            ["Results"],
        ),
    ]


@pytest.mark.asyncio
async def test_replace_stores_chunks_and_parents(database_url, sample_pages):
    engine = make_engine(type("Settings", (), {"database_url": database_url})())

    try:
        async with make_sessionmaker(engine)() as session:
            document = Document(
                external_id="chunk:TEST001",
                title="Chunk storage test",
                doc_type="xml",
                sha256=hashlib.sha256(b"test-1").hexdigest(),
                metadata_={"study_type": "randomized trial"},
            )
            session.add(document)
            await session.flush()

            for page_no, text, headings in sample_pages:
                session.add(
                    Page(
                        document_id=document.id,
                        page_no=page_no,
                        text=text,
                        headings=headings,
                    )
                )
            await session.commit()

            pieces = chunk_pages(
                sample_pages,
                strategy="structure",
                max_tokens=100,
                overlap=10,
            )
            repository = ChunkRepository(session)
            count = await repository.replace(document, "structure", pieces)

            assert count == sum(piece.kind != "parent" for piece in pieces)
            assert await repository.exists(document.id, "structure")

            chunks = list(
                await session.scalars(
                    select(Chunk).where(
                        Chunk.document_id == document.id,
                        Chunk.strategy == "structure",
                    )
                )
            )
            assert len(chunks) == len(pieces)
            assert any(chunk.kind == "parent" for chunk in chunks)
            assert all(chunk.metadata_["study_type"] == "randomized trial" for chunk in chunks)

    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_replace_does_not_duplicate_chunks(database_url, sample_pages):
    engine = make_engine(type("Settings", (), {"database_url": database_url})())

    try:
        async with make_sessionmaker(engine)() as session:
            document = Document(
                external_id="chunk:TEST002",
                title="Chunk replacement test",
                doc_type="xml",
                sha256=hashlib.sha256(b"test-2").hexdigest(),
            )
            session.add(document)
            await session.flush()

            for page_no, text, headings in sample_pages:
                session.add(
                    Page(
                        document_id=document.id,
                        page_no=page_no,
                        text=text,
                        headings=headings,
                    )
                )
            await session.commit()

            repository = ChunkRepository(session)
            pieces = chunk_pages(
                sample_pages,
                strategy="structure",
                max_tokens=100,
            )

            first_count = await repository.replace(document, "structure", pieces)
            second_count = await repository.replace(document, "structure", pieces)

            chunks = list(
                await session.scalars(
                    select(Chunk).where(
                        Chunk.document_id == document.id,
                        Chunk.strategy == "structure",
                    )
                )
            )

            assert first_count == second_count
            assert len(chunks) == len(pieces)
            assert len({chunk.ordinal for chunk in chunks}) == len(chunks)

    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_refresh_metadata_updates_existing_chunks(database_url, sample_pages):
    engine = make_engine(type("Settings", (), {"database_url": database_url})())

    try:
        async with make_sessionmaker(engine)() as session:
            document = Document(
                external_id="chunk:TEST003",
                title="Metadata refresh test",
                doc_type="xml",
                sha256=hashlib.sha256(b"test-3").hexdigest(),
                metadata_={"study_type": "unknown"},
            )
            session.add(document)
            await session.flush()

            for page_no, text, headings in sample_pages:
                session.add(
                    Page(
                        document_id=document.id,
                        page_no=page_no,
                        text=text,
                        headings=headings,
                    )
                )
            await session.commit()

            repository = ChunkRepository(session)
            pieces = chunk_pages(
                sample_pages,
                strategy="structure",
                max_tokens=100,
            )
            await repository.replace(document, "structure", pieces)

            document.metadata_ = {
                "study_type": "randomized trial",
                "population": "adults",
            }
            await session.commit()
            await repository.refresh_metadata(document)

            chunks = list(
                await session.scalars(select(Chunk).where(Chunk.document_id == document.id))
            )

            assert chunks
            assert all(chunk.metadata_["study_type"] == "randomized trial" for chunk in chunks)
            assert all(chunk.metadata_["population"] == "adults" for chunk in chunks)

    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_stats_and_sample_return_stored_chunks(database_url, sample_pages):
    engine = make_engine(type("Settings", (), {"database_url": database_url})())

    try:
        async with make_sessionmaker(engine)() as session:
            document = Document(
                external_id="chunk:TEST004",
                title="Chunk statistics test",
                doc_type="xml",
                sha256=hashlib.sha256(b"test-4").hexdigest(),
            )
            session.add(document)
            await session.flush()

            for page_no, text, headings in sample_pages:
                session.add(
                    Page(
                        document_id=document.id,
                        page_no=page_no,
                        text=text,
                        headings=headings,
                    )
                )
            await session.commit()

            repository = ChunkRepository(session)
            pieces = chunk_pages(
                sample_pages,
                strategy="structure",
                max_tokens=100,
            )
            await repository.replace(document, "structure", pieces)

            stats = await repository.stats(
                "structure",
                limit_tokens=100,
            )
            samples = await repository.sample(
                "structure",
                count=1000,
                seed=42,
            )

            assert stats["documents"] >= 1
            assert stats["chunks"] > 0
            assert stats["tokens"] > 0
            assert samples
            assert any(sample["document"] == "Chunk statistics test" for sample in samples)

    finally:
        await engine.dispose()
