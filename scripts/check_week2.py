"""Week 2 self-check for GlucoLit.

Run:
    uv run python scripts/check_week2.py
    uv run python scripts/check_week2.py https://glucolit-main.onrender.com

Standard library only. Local checks are read-only.
The optional live check makes one LLM chat request and two
unauthenticated security checks; it does not create ingestion jobs.
"""

import json
import re
import subprocess
import sys
import tomllib
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path.cwd()
OK, BAD, WARN = "[OK] ", "[FAIL] ", "[WARN] "
results: list[tuple[str, bool]] = []


def check(day: str, label: str, passed: bool, hint: str = "") -> None:
    mark = OK if passed else BAD
    print(f"{mark}{label}")
    if not passed and hint:
        print(f"       -> {hint}")
    results.append((day, passed))


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)


def exists(path: str) -> bool:
    return (ROOT / path).exists()


def request_status(url: str, method: str = "GET", data=None) -> int:
    payload = None
    headers = {}
    if data is not None:
        payload = json.dumps(data).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=payload, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=90) as response:
            response.read()
            return response.status
    except urllib.error.HTTPError as error:
        error.read()
        return error.code


def main() -> int:
    live = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else None

    if not exists("pyproject.toml"):
        print("Run this script from the project root.")
        return 2

    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    pkg = project["project"]["name"].replace("-", "_")
    notes = (ROOT / "NOTES.md").read_text(encoding="utf-8") if exists("NOTES.md") else ""

    print("\nD06 - Corpus collection")
    for path in [
        "scripts/fetch.py",
        "data/sources.csv",
        "data/manifest.jsonl",
        "docs/CAPACITY.md",
    ]:
        check("D06", path, exists(path), "Check the corpus collection files.")

    sources = ROOT / "data/sources.csv"
    source_rows = (
        max(0, sum(1 for _ in sources.open(encoding="utf-8-sig")) - 1) if sources.exists() else 0
    )
    check(
        "D06",
        f"Source catalogue has at least 100 entries ({source_rows} found)",
        source_rows >= 100,
        "Review data/sources.csv and the source discovery results.",
    )
    check(
        "D06",
        "NOTES.md contains D06 documentation",
        "## D06" in notes,
        "Add the D06 collection notes.",
    )

    print("\nD07 - Parsing")
    for path in [
        f"src/{pkg}/ingest/parse.py",
        f"src/{pkg}/ingest/store.py",
        "scripts/parse_corpus.py",
        "scripts/verify_parsed.py",
        "data/parser_comparison.csv",
    ]:
        check("D07", path, exists(path), "Check the parsing implementation.")

    check(
        "D07",
        "NOTES.md contains D07 documentation",
        "## D07" in notes,
        "Document parsing results and limitations.",
    )
    check(
        "D07",
        "Parser comparison is documented",
        "Parser comparison" in notes and "Trafilatura" in notes,
        "Document the JATS and Trafilatura comparison.",
    )

    print("\nD08 - LLM gateway and API")
    for path in [
        f"src/{pkg}/llm/gateway.py",
        f"src/{pkg}/api/routes/chat.py",
        "prompts/chat_system_v1.md",
        ".env.example",
    ]:
        check("D08", path, exists(path), "Check the gateway/API files.")

    env_example = (
        (ROOT / ".env.example").read_text(encoding="utf-8") if exists(".env.example") else ""
    )
    for variable in ["GEMINI_API_KEY", "GROQ_API_KEY"]:
        found = re.search(rf"^{variable}=", env_example, flags=re.M)
        check(
            "D08",
            f".env.example defines {variable}",
            bool(found),
            "Add the variable name without a real secret value.",
        )

    check(
        "D08",
        "NOTES.md contains D08 documentation",
        "## D08" in notes,
        "Document gateway, fallback and API verification.",
    )

    print("\nD09 - Prompts and metadata extraction")
    for path in [
        f"src/{pkg}/llm/classify.py",
        f"src/{pkg}/llm/extract.py",
        f"src/{pkg}/llm/doc_meta.py",
        f"src/{pkg}/llm/prompts.py",
        "eval/prompt_testset.jsonl",
    ]:
        check("D09", path, exists(path), "Check the prompt/extraction files.")

    classify_prompts = list(ROOT.glob("prompts/classify_v*.md"))
    extract_prompts = list(ROOT.glob("prompts/extract_v*.md"))
    check(
        "D09",
        f"At least 2 classifier prompts ({len(classify_prompts)} found)",
        len(classify_prompts) >= 2,
    )
    check(
        "D09",
        f"At least 2 extraction prompts ({len(extract_prompts)} found)",
        len(extract_prompts) >= 2,
    )

    testset = ROOT / "eval/prompt_testset.jsonl"
    test_count = 0
    if testset.exists():
        for line in testset.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    json.loads(line)
                    test_count += 1
                except json.JSONDecodeError:
                    pass

    check(
        "D09",
        f"Prompt test set has at least 20 valid JSON lines ({test_count} found)",
        test_count >= 20,
    )
    check(
        "D09",
        "NOTES.md contains D09 documentation",
        "## D09" in notes,
    )

    print("\nD10 - Background ingestion")
    for path in [
        f"src/{pkg}/ingest/worker.py",
        f"src/{pkg}/ingest/queue.py",
        f"src/{pkg}/api/routes/ingest.py",
        "alembic/versions/77f4ec15cf13_add_ingest_jobs_and_ingest_items.py",
        "scripts/ingest_report.py",
        "scripts/show_jobs.py",
        "docs/INGEST_REPORT.md",
    ]:
        check("D10", path, exists(path), "Check the ingestion implementation.")

    ingest_api = (
        (ROOT / f"src/{pkg}/api/routes/ingest.py").read_text(encoding="utf-8")
        if exists(f"src/{pkg}/api/routes/ingest.py")
        else ""
    )
    check(
        "D10",
        "Dead-letter endpoint exists",
        '@router.get("/dead-letter")' in ingest_api,
    )
    check(
        "D10",
        "Ingestion API checks admin token",
        "verify_admin" in ingest_api and "X-Admin-Token" in ingest_api,
    )
    check(
        "D10",
        "NOTES.md contains D10 documentation",
        "## Day 10" in notes,
    )

    worker_tests = run(["uv", "run", "pytest", "tests/unit/test_worker.py", "-q"])
    check(
        "D10",
        "Worker unit tests pass",
        worker_tests.returncode == 0,
        worker_tests.stdout[-1200:] or worker_tests.stderr[-1200:],
    )

    print("\nOverall quality")
    tests = run(["uv", "run", "poe", "test"])
    summary = re.findall(r"\d+ passed[^\n]*", tests.stdout + tests.stderr)
    check(
        "QUALITY",
        "Full test suite passes",
        tests.returncode == 0,
        summary[-1] if summary else "Run uv run poe test and inspect failures.",
    )

    lint = run(["uv", "run", "poe", "lint"])
    check(
        "QUALITY",
        "Lint and formatting pass",
        lint.returncode == 0,
        lint.stdout[-1200:] or lint.stderr[-1200:],
    )

    if live:
        print(f"\nLive API - {live}")
        try:
            with urllib.request.urlopen(f"{live}/health", timeout=90) as response:
                health = json.loads(response.read())
            check(
                "LIVE",
                "GET /health returns HTTP 200",
                True,
            )
            print(f"       App: {health.get('app')}; version: {health.get('version')}")

            chat_req = urllib.request.Request(
                f"{live}/v1/chat",
                data=json.dumps(
                    {
                        "message": "Reply with OK.",
                        "stream": False,
                    }
                ).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(chat_req, timeout=120) as response:
                chat = json.loads(response.read())
            check(
                "LIVE",
                "POST /v1/chat returns an answer",
                bool(chat.get("answer")),
                "Inspect Render logs and provider availability.",
            )
            print(f"       Provider: {chat.get('usage', {}).get('provider', 'not reported')}")

            with urllib.request.urlopen(f"{live}/v1/usage", timeout=90) as response:
                usage = json.loads(response.read())
            check(
                "LIVE",
                "GET /v1/usage returns usage data",
                isinstance(usage.get("days"), list) and "calls" in usage,
            )

            ingest_status = request_status(
                f"{live}/v1/ingest",
                method="POST",
                data={"limit": 1},
            )
            check(
                "LIVE",
                f"POST /v1/ingest without token returns 401 ({ingest_status})",
                ingest_status == 401,
                "Check that ingestion requires the admin token.",
            )

            dead_status = request_status(f"{live}/v1/ingest/dead-letter")
            check(
                "LIVE",
                f"GET /v1/ingest/dead-letter without token returns 401 ({dead_status})",
                dead_status == 401,
                "Check that dead-letter access requires the admin token.",
            )
        except Exception as error:
            check("LIVE", "Live API checks completed", False, str(error))

    total = len(results)
    passed = sum(ok for _, ok in results)
    print(f"\n{passed} of {total} checks passed.")

    for day in ["D06", "D07", "D08", "D09", "D10", "QUALITY", "LIVE"]:
        failures = [label for group, label in results if group == day and not label]
        if failures:
            print(f"Review {day}: {len(failures)} check(s) need attention.")
            break
    else:
        print("All Week 2 checks passed!")

    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
