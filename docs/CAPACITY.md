# Capacity plan: GlucoLit

<!-- generated:start -->
| Measurement | Current corpus | Full target |
|---|---:|---:|
| Papers | 500 | 500 |
| Estimated pages | 6,084 | 6,084 |
| Estimated tokens | 3,791,219 | 3,791,219 |
| Tokens per page | 623 | 623 |
| Chunks (500 tokens each) | 7,583 | 7,583 |
| Embedding cost | Rs 72.03 | Rs 72.03 |
| Vector storage (1024 dimensions, float32) | 29.62 MiB | 29.62 MiB |

**Assumptions:** 0.20 USD per million tokens, Rs 95.00 per USD.
1024 embedding dimensions, 500 tokens per chunk, and 4 bytes per vector value.
Storage excludes PostgreSQL indexes, metadata, and text.

**Measurement note:** Token counts and pages are estimates based on XML body text.
They are not actual embedding tokenizer measurements or PDF page counts.
<!-- generated:end -->

## Vector capacity estimate

<!-- vectors:start -->
Measured today: 17,113 chunks from 491 files = 34.9 chunks per file, 4,830,158 tokens.

| | Today | Full target (5,000 files) |
|---|---|---|
| Chunks | 17,113 | 174,267 |
| Vectors at 256 numbers | 17.5 MB | 178.4 MB |
| The same at 3072 numbers | 210.3 MB | 2141.4 MB |
| The same at 256 numbers | 17.5 MB | 178.4 MB |
| Embedding everything once, list price | Rs 68.83 | Rs 700.91 |

Rule: memory = chunks x numbers per vector x 4 bytes. Allow the same again for the index.
For 1,000,000 chunks at 256 numbers: 1.0 GB of vectors.

Note: API embedding cost is a list-price estimate. The selected local FastEmbed model has no API charge.
<!-- vectors:end -->
## Day 6 vs Day 12 comparison

| Measurement | Day 6 estimate | Day 12 measured |
|---|---:|---:|
| Papers / files | 500 | 491 |
| Pages | 6,084 (estimated) | Actual page count not reported |
| Tokens | 3,791,219 (estimated) | 4,830,158 |
| Chunks | 7,583 (500 tokens each) | 17,113 |
| Embedding dimensions | 1,024 | 256 |
| Vector storage | 29.62 MiB | 17.5 MB |
| Embedding cost | Rs 72.03 (estimate) | Rs 0 API cost using local FastEmbed |

**What changed:** Day 6 used an estimated 500-token chunk size and 1,024 dimensions. Day 12 measured the actual chunk corpus and selected the 256-dimensional local BGE model. The two chunk counts are based on different methods, so they should not be treated as a direct performance comparison.
