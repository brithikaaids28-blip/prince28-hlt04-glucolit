"""Your questions, each with the place where its answer is: the yardstick for retrieval.

eval/retrieval_set.jsonl has one JSON object per line:

    {"q": "How do I declare a path parameter?", "expect": [{"doc": "path-params", "page": 1}]}
    {"q": "How many requests per second on Render?", "expect": []}

"doc" is a few characters of the document's title, URL, file path or
document ID (case-insensitive). "page" is optional. An empty "expect"
means: no document answers this, the product must refuse.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Case:
    q: str
    expect: list[dict] = field(default_factory=list)

    @property
    def answerable(self) -> bool:
        return bool(self.expect)


def load_cases(path: Path) -> list[Case]:
    cases = []

    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue

        try:
            row = json.loads(line)
            question = row["q"].strip()
        except (json.JSONDecodeError, KeyError, AttributeError) as exc:
            raise ValueError(f"{path} line {number}: not a JSON object with a 'q'") from exc

        text = json.dumps(row)
        if "TODO" in text:
            continue

        cases.append(Case(question, list(row.get("expect") or [])))

    return cases


def matches(expect: dict, row: dict) -> bool:
    """Check whether a result matches the expected document and page."""
    wanted = str(expect.get("doc", "")).lower()

    place = " ".join(str(row.get(key) or "") for key in ("doc", "document", "url", "path")).lower()

    if not wanted or wanted not in place:
        return False

    page = expect.get("page")

    return page is None or (
        row.get("page_no") is not None
        and row.get("page_end") is not None
        and int(row["page_no"]) <= int(page) <= int(row["page_end"])
    )


def first_hit(case: Case, rows: list[dict]) -> int | None:
    """Return the rank of the first result in an expected place."""
    for rank, row in enumerate(rows, start=1):
        if any(matches(expect, row) for expect in case.expect):
            return rank

    return None


def summarise(ranks: list[int | None], k: int = 5) -> dict[str, float]:
    """Calculate Hit@k and mean reciprocal rank."""
    if not ranks:
        return {"hit": 0.0, "mrr": 0.0}

    hit = sum(rank is not None and rank <= k for rank in ranks) / len(ranks)

    mrr = sum(1 / rank for rank in ranks if rank is not None) / len(ranks)

    return {
        "hit": round(hit, 3),
        "mrr": round(mrr, 3),
    }
