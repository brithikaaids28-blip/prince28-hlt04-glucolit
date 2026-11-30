"""Report chunking statistics, spot checks and write results to NOTES.md."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from glucolit.config import get_settings  # noqa: E402
from glucolit.db.chunks import BUCKETS, ChunkRepository  # noqa: E402
from glucolit.db.session import AsyncSessionLocal, engine  # noqa: E402

NOTES_PATH = ROOT / "NOTES.md"
START_MARKER = "<!-- chunks:start -->"
END_MARKER = "<!-- chunks:end -->"


def print_stats(stats: dict) -> None:
    """Print summary statistics for one chunking strategy."""
    print(f"\n{'=' * 60}")
    print(f"Strategy: {stats['strategy']}")
    print(f"{'=' * 60}")
    print(f"Documents:       {stats['documents']}")
    print(f"Chunks:          {stats['chunks']}")
    print(f"Parent chunks:   {stats['parents']}")
    print(f"Total tokens:    {stats['tokens']:,}")
    print(f"Biggest doc:     {stats['biggest'] or 'None'}")
    print(f"Token min:       {stats['min']}")
    print(f"Token p10:       {stats['p10']}")
    print(f"Token median:    {stats['median']}")
    print(f"Token p90:       {stats['p90']}")
    print(f"Token max:       {stats['max']}")
    print(f"Tiny (<20):      {stats['tiny']}")
    print(f"Over limit:      {stats['over']}")
    print(f"Duplicate hashes:{stats['duplicates']}")

    print("\nChunk kinds:")
    for kind, count in sorted(stats["kinds"].items()):
        print(f"  {kind:12} {count:>8,}")

    print("\nToken-size histogram:")
    edges = [*BUCKETS, 10**9]
    for low, high, count in zip(edges, edges[1:], stats["histogram"], strict=False):
        label = f"{low}-{high - 1}" if high != 10**9 else f"{low}+"
        print(f"  {label:12} {count:>8,}")


def print_samples(samples: list[dict]) -> None:
    """Print randomly selected non-parent chunks."""
    print(f"\nSpot-check chunks: {len(samples)}")
    print("-" * 60)

    for number, sample in enumerate(samples, start=1):
        print(f"\nSpot check: {number}")
        print(f"ID:       {sample['id']}")
        print(f"Document: {sample['document']}")
        print(f"Page:     {sample['page']}")
        print(f"Headings: {' > '.join(sample['headings'])}")
        print(f"Kind:     {sample['kind']}")
        print(f"Tokens:   {sample['tokens']}")
        print(f"Text:\n{sample['text'][:1000]}")

        if len(sample["text"]) > 1000:
            print("... [truncated]")


def render_report(all_stats: list[dict], limit_tokens: int) -> str:
    """Create a Markdown report for NOTES.md."""
    lines = [
        "## Day 11 - Chunking comparison",
        "",
        f"Token limit: {limit_tokens}",
        "",
        "| Metric | Structure | Fixed |",
        "|---|---:|---:|",
    ]

    metrics = [
        ("Documents", "documents"),
        ("Chunks", "chunks"),
        ("Parent chunks", "parents"),
        ("Total tokens", "tokens"),
        ("Minimum tokens", "min"),
        ("P10 tokens", "p10"),
        ("Median tokens", "median"),
        ("P90 tokens", "p90"),
        ("Maximum tokens", "max"),
        ("Tiny chunks (<20)", "tiny"),
        ("Over limit", "over"),
        ("Duplicate hashes", "duplicates"),
    ]

    by_strategy = {item["strategy"]: item for item in all_stats}

    for label, key in metrics:
        structure = by_strategy.get("structure", {}).get(key, "—")
        fixed = by_strategy.get("fixed", {}).get(key, "—")
        lines.append(
            f"| {label} | {structure:,} | {fixed:,} |"
            if isinstance(structure, int) and isinstance(fixed, int)
            else f"| {label} | {structure} | {fixed} |"
        )

    lines.extend(["", "### Token-size histograms", ""])

    edges = [*BUCKETS, 10**9]
    for stats in all_stats:
        lines.append(f"**{stats['strategy'].title()}**")
        lines.append("")
        lines.append("| Token range | Chunks |")
        lines.append("|---|---:|")

        for low, high, count in zip(edges, edges[1:], stats["histogram"], strict=False):
            label = f"{low}-{high - 1}" if high != 10**9 else f"{low}+"
            lines.append(f"| {label} | {count:,} |")

        lines.append("")

    return "\n".join(lines)


def write_notes(report: str) -> None:
    """Insert or replace the generated report between markers."""
    content = NOTES_PATH.read_text(encoding="utf-8")

    if START_MARKER in content and END_MARKER in content:
        start = content.index(START_MARKER)
        end = content.index(END_MARKER) + len(END_MARKER)

        if end < start:
            raise ValueError("NOTES.md chunk markers are in the wrong order.")

        replacement = f"{START_MARKER}\n\n{report}\n\n{END_MARKER}"
        content = content[:start] + replacement + content[end:]
    else:
        block = f"\n\n{START_MARKER}\n\n{report}\n\n{END_MARKER}\n"
        content = content.rstrip() + block

    NOTES_PATH.write_text(content, encoding="utf-8")
    print(f"\nWritten to {NOTES_PATH.name} between the chunks markers.")


async def main() -> None:
    parser = argparse.ArgumentParser(
        description="Inspect GlucoLit chunking statistics and spot checks."
    )
    parser.add_argument(
        "--strategy",
        choices=("structure", "fixed", "both"),
        default="both",
        help="Strategy to inspect (default: both).",
    )
    parser.add_argument(
        "--spot",
        "--samples",
        dest="sample_count",
        type=int,
        default=5,
        help="Number of reproducible sample chunks (default: 5).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=11,
        help="Random seed for reproducible spot checks (default: 11).",
    )
    parser.add_argument(
        "--limit-tokens",
        type=int,
        default=None,
        help="Chunk token limit used for the over-limit statistic.",
    )

    args = parser.parse_args()

    if args.sample_count < 0:
        parser.error("--spot cannot be negative")
    if args.limit_tokens is not None and args.limit_tokens < 1:
        parser.error("--limit-tokens must be positive")

    settings = get_settings()
    limit_tokens = args.limit_tokens or settings.chunk_tokens
    strategies = ("structure", "fixed") if args.strategy == "both" else (args.strategy,)

    all_stats = []

    try:
        async with AsyncSessionLocal() as session:
            repository = ChunkRepository(session)

            for strategy in strategies:
                stats = await repository.stats(strategy, limit_tokens)
                all_stats.append(stats)
                print_stats(stats)

                if args.sample_count:
                    samples = await repository.sample(
                        strategy,
                        args.sample_count,
                        args.seed,
                    )
                    print_samples(samples)

        report = render_report(all_stats, limit_tokens)
        write_notes(report)

    finally:
        await engine.dispose()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nStatistics interrupted.")
        raise SystemExit(130) from None
