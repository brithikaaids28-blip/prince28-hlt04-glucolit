"""Tests for fixed and structure-aware document chunking."""

import pytest

from glucolit.ingest.chunk import (
    Block,
    Piece,
    chunk_fixed,
    chunk_pages,
    chunk_structure,
    merge_tiny,
    split_blocks,
    split_long,
    split_rows,
    to_blocks,
    tokens,
)

PAGES = [
    (
        1,
        "First paragraph with enough words to make a useful chunk.\n\n"
        "Second paragraph with more useful information.",
        [],
    )
]


def test_tokens_estimates_four_characters_per_token():
    assert tokens("a" * 400) == 100


def test_tokens_returns_at_least_one():
    assert tokens("") == 1


def test_chunk_fixed_returns_pieces():
    pieces = chunk_fixed(PAGES, max_tokens=10, overlap=2)
    assert pieces
    assert all(isinstance(piece, Piece) for piece in pieces)


def test_chunk_fixed_preserves_page_number():
    pieces = chunk_fixed(PAGES, max_tokens=10, overlap=2)
    assert all(piece.page_no == 1 for piece in pieces)


def test_chunk_fixed_rejects_overlap_equal_to_size():
    with pytest.raises(ValueError):
        chunk_fixed(PAGES, max_tokens=10, overlap=10)


def test_chunk_fixed_empty_pages():
    assert chunk_fixed([]) == []


def test_split_blocks_detects_paragraphs():
    blocks, _ = split_blocks("First paragraph.\n\nSecond paragraph.")
    assert len(blocks) == 2
    assert all(kind == "text" for kind, _ in blocks)


def test_split_blocks_detects_headings():
    blocks, _ = split_blocks("# Introduction\nSome text.")
    assert blocks[0][0] == "heading"
    assert blocks[1][0] == "text"


def test_split_blocks_detects_lists():
    blocks, _ = split_blocks("- First item\n- Second item")
    assert blocks[0][0] == "list"


def test_split_blocks_detects_tables():
    blocks, _ = split_blocks("| Name | Value |\n|---|---|\n| A | 1 |")
    assert blocks[0][0] == "table"


def test_split_blocks_detects_code():
    blocks, in_code = split_blocks("```python\nprint('hello')\n```")
    assert blocks[0][0] == "code"
    assert not in_code


def test_to_blocks_tracks_headings():
    blocks = to_blocks([(1, "# Introduction\nA paragraph.", [])])
    assert blocks
    assert blocks[0].headings == ["Introduction"]


def test_split_long_splits_large_paragraph():
    text = " ".join(["This is a sentence."] * 30)
    parts = split_long(text, max_tokens=10)
    assert len(parts) > 1


def test_split_rows_preserves_table_header():
    block = Block(
        "table",
        "| Name | Value |\n|---|---|\n" + "\n".join(f"| row{i} | value{i} |" for i in range(20)),
        1,
        [],
    )
    parts = split_rows(block, max_tokens=10)
    assert len(parts) > 1
    assert all("| Name | Value |" in part for part in parts)


def test_merge_tiny_combines_small_units():
    units = [
        ("text", "Short.", 1, 1),
        ("text", "Another short sentence.", 1, 1),
    ]
    merged = merge_tiny(units, max_tokens=100)
    assert len(merged) == 1


def test_chunk_structure_and_dispatch():
    pieces = chunk_structure(PAGES, max_tokens=100)
    assert pieces
    assert chunk_pages(PAGES, "structure", 100) == pieces
