from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO_API = "research/product_demo/api.py"
DEMO_TESTS = "research/product_demo/test_api.py"
FILES = (
    "pyproject.toml",
    *(
        DEMO_API,
        DEMO_TESTS,
        "research/product_demo/__init__.py",
        "research/product_demo/fixtures.py",
        "research/product_demo/web/index.html",
        "research/product_demo/web/styles.css",
        "research/product_demo/web/app.js",
    ),
)


@dataclass(frozen=True)
class Mutation:
    id: str
    target: str
    before: str
    after: str
    test: str


MUTATIONS = (
    Mutation(
        "allow-coverage-complete-demo",
        DEMO_API,
        "or bundle.rules.coverage_complete",
        "",
        f"{DEMO_TESTS}::test_demo_fails_closed_on_complete_coverage",
    ),
    Mutation(
        "allow-conflicting-json-members",
        DEMO_API,
        "if len(fields) != len(pairs):",
        "if False:",
        f"{DEMO_TESTS}::test_duplicate_json_members_and_unexpected_errors_fail_safely",
    ),
    Mutation(
        "allow-fixture-content-drift",
        DEMO_API,
        "or bundle_digest(bundle) != pin",
        "",
        f"{DEMO_TESTS}::test_modified_demo_fixtures_are_withheld_on_every_surface[excerpt]",
    ),
    Mutation(
        "accept-future-source-date",
        DEMO_API,
        "or not any(document.publication_date == publication for document in bundle.documents)\n"
        "        or any(\n"
        "            document.publication_date is None or document.publication_date > publication\n"
        "            for document in bundle.documents\n"
        "        )",
        "",
        f"{DEMO_TESTS}::test_modified_demo_fixtures_are_withheld_on_every_surface[future-source]",
    ),
    Mutation(
        "allow-errant-definitive-demo-verdict",
        DEMO_API,
        "if report.decision is not Decision.NEEDS_VERIFICATION:",
        "if False:",
        f"{DEMO_TESTS}::test_demo_rejects_definitive_result_even_if_evaluator_misbehaves",
    ),
    Mutation(
        "ignore-the-replay-date",
        DEMO_API,
        "or publication >= REPLAY.date()",
        "",
        f"{DEMO_TESTS}::test_future_or_same_day_edition_is_blocked_even_when_source_matches[18]",
    ),
    Mutation(
        "allow-conflicting-citation-identifiers",
        DEMO_API,
        " or established != reference:",
        ":",
        f"{DEMO_TESTS}::test_citation_id_conflict_is_blocked_even_with_a_matching_fixture_pin",
    ),
)


def run_test(root: Path, test: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-x", "--tb=short", test],
        cwd=root,
        env=os.environ | {"PYTHONPATH": str(root / "src"), "PYTHONUTF8": "1"},
        text=True,
        encoding="utf-8",
        capture_output=True,
        timeout=50,
        check=False,
    )


def execute(mutation: Mutation, files: tuple[str, ...] = FILES) -> dict[str, str | int]:
    with tempfile.TemporaryDirectory(prefix="niyuktilens-mutant-") as directory:
        isolated = Path(directory)
        shutil.copytree(
            ROOT / "src", isolated / "src", ignore=shutil.ignore_patterns("__pycache__")
        )
        for relative in files:
            path = isolated / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / relative, path)
        target = isolated / mutation.target
        original = target.read_text(encoding="utf-8")
        if original.count(mutation.before) != 1:
            raise ValueError(f"Expected one mutation anchor for {mutation.id}")
        baseline = run_test(isolated, mutation.test)
        if baseline.returncode:
            raise RuntimeError(
                f"Unmutated baseline did not pass for {mutation.id}: {baseline.stdout}"
            )
        target.write_text(original.replace(mutation.before, mutation.after, 1), encoding="utf-8")
        try:
            result = run_test(isolated, mutation.test)
        except subprocess.TimeoutExpired:
            return {"id": mutation.id, "test": mutation.test, "outcome": "TIMEOUT"}
        outcome = "SURVIVED"
        diagnostic = next(
            (line.strip() for line in result.stdout.splitlines() if line.startswith("E ")), ""
        )
        assertion_failed = diagnostic.startswith(
            (
                "E   assert ",
                "E   AssertionError",
                "E   Failed: DID NOT RAISE",
            )
        )
        if result.returncode == 1 and assertion_failed and "FAILURES" in result.stdout:
            outcome = "KILLED"
        elif result.returncode != 0:
            outcome = "ERROR"
        return {
            "id": mutation.id,
            "test": mutation.test,
            "outcome": outcome,
            "baseline_exit_code": baseline.returncode,
            "mutant_exit_code": result.returncode,
            "diagnostic": diagnostic,
        }


def main() -> int:
    results = [execute(mutation) for mutation in MUTATIONS]
    counts = {
        status.lower(): sum(item["outcome"] == status for item in results)
        for status in ("KILLED", "SURVIVED", "ERROR", "TIMEOUT")
    }
    print(json.dumps({"attempted": len(results), **counts, "mutants": results}, indent=2))
    return int(counts["killed"] != len(results))


if __name__ == "__main__":
    raise SystemExit(main())
