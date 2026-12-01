from types import SimpleNamespace

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from glucolit.db.models import (
    Chunk,
    Document,
    EmbeddingCache,
    IngestItem,
    IngestJob,
)
from glucolit.ingest import worker
from glucolit.ingest.embed import FakeEmbedder
from glucolit.ingest.parse import ParsedDoc, ParsedPage


@pytest.mark.asyncio
async def test_ingest_job_chunks_embeds_and_refreshes_metadata(database_url, monkeypatch, tmp_path):
    engine = create_async_engine(database_url)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    try:
        async with session_factory() as session, session.begin():
            job = IngestJob(id="integration-job-1", requested=1)
            session.add(job)

            item = IngestItem(
                job_id=job.id,
                record={
                    "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC1234567/",
                    "source": "PMC",
                    "licence": "CC BY 4.0",
                    "title": "Integration Diabetes Study",
                },
            )
            session.add(item)
            await session.flush()
            item_id = item.id

        raw_dir = tmp_path / "raw"
        manifest_path = tmp_path / "manifest.jsonl"

        fake_embedder = FakeEmbedder(model="integration-fake", dims=64)

        monkeypatch.setattr(worker, "AsyncSessionLocal", session_factory)
        monkeypatch.setattr(worker, "RAW", raw_dir)
        monkeypatch.setattr(worker, "MANIFEST", manifest_path)
        monkeypatch.setattr(
            worker,
            "get_settings",
            lambda: SimpleNamespace(
                chunk_strategy="structure",
                chunk_tokens=400,
                chunk_overlap=60,
                embed_batch=16,
                embed_tpm=25000,
            ),
        )
        monkeypatch.setattr(worker, "get_pmcid", lambda url: "PMC1234567")
        monkeypatch.setattr(worker, "latest", lambda *args: "extract_v1")
        monkeypatch.setattr(worker, "read_prompt", lambda *args: "test prompt")

        async def fake_download(source, client, robots, gate, manifest):
            path = raw_dir / worker.filename_for(source.url)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("integration test content", encoding="utf-8")
            return True

        monkeypatch.setattr(worker, "download_one", fake_download)

        long_text = (
            "This diabetes research study examines clinical outcomes among adults "
            "with type 2 diabetes. The researchers collected patient information "
            "and evaluated treatment outcomes. "
        ) * 8

        parsed = ParsedDoc(
            parser="test-parser",
            kind="xml",
            title="Integration Diabetes Study",
            pages=[
                ParsedPage(
                    page_no=1,
                    text=f"# Introduction\n\n{long_text}",
                    headings=["Introduction"],
                ),
                ParsedPage(
                    page_no=2,
                    text=f"# Results\n\n{long_text}",
                    headings=["Results"],
                ),
            ],
        )

        monkeypatch.setattr(worker, "parse_file", lambda path: parsed)

        async def fake_extract_metadata(gateway, prompt, version, text, pmcid):
            async with session_factory() as session:
                result = await session.execute(
                    select(Document).where(Document.external_id == "parsed:PMC1234567")
                )
                document = result.scalar_one()

                chunks = await session.execute(
                    select(Chunk).where(Chunk.document_id == document.id)
                )
                assert chunks.scalars().all()

                # Embedding must happen before metadata extraction.
                cached = await session.scalar(select(func.count()).select_from(EmbeddingCache))
                assert cached > 0

            metadata = SimpleNamespace(
                model_dump=lambda: {
                    "journal": "Integration Test Journal",
                    "study_type": "RCT",
                }
            )
            return metadata, None

        monkeypatch.setattr(
            worker,
            "extract_metadata",
            fake_extract_metadata,
        )

        ctx = {
            "manifest": object(),
            "http_client": object(),
            "robots": object(),
            "host_gate": object(),
            "embedder": fake_embedder,
            "embed_pace": None,
        }

        await worker.process_ingest_item(ctx, item_id, object())

        async with session_factory() as session:
            item = await session.get(IngestItem, item_id)

            assert item.status == "done"
            assert item.attempts == 1
            assert item.pages == 2

            result = await session.execute(
                select(Document).where(Document.external_id == "parsed:PMC1234567")
            )
            document = result.scalar_one()

            assert document.metadata_["journal"] == "Integration Test Journal"
            assert document.metadata_["study_type"] == "RCT"

            result = await session.execute(select(Chunk).where(Chunk.document_id == document.id))
            chunks = result.scalars().all()

            assert chunks
            assert all(chunk.metadata_["journal"] == "Integration Test Journal" for chunk in chunks)
            assert all(chunk.metadata_["study_type"] == "RCT" for chunk in chunks)

            result = await session.execute(
                select(EmbeddingCache).where(
                    EmbeddingCache.model == "integration-fake",
                    EmbeddingCache.dims == 64,
                )
            )
            cached_vectors = result.scalars().all()

            searchable_chunks = [chunk for chunk in chunks if chunk.kind != "parent"]

            assert cached_vectors
            assert len(cached_vectors) == len({chunk.sha256 for chunk in searchable_chunks})
            assert fake_embedder.calls > 0

    finally:
        await engine.dispose()
