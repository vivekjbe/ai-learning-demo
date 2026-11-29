"""CLI runner for the Phase 7 golden-query evaluation suite."""

import argparse
import json
from pathlib import Path
import sys

from src.config.logging import configure_logging
from src.config.settings import get_settings
from src.eval.golden import run_evaluation
from src.ingestion.store import RestaurantStore
from src.llm.client import build_llm_client


def main() -> int:
    parser = argparse.ArgumentParser(description="Run golden-query evaluation suite.")
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Force deterministic offline mode without calling external LLM APIs.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional path to write JSON evaluation report.",
    )
    args = parser.parse_args()

    settings = get_settings()
    secret = settings.resolve_llm_api_key()
    configure_logging(settings.log_level, secrets=(secret,) if secret else ())

    store = RestaurantStore(settings.db_path)
    if not store.is_ready():
        print(
            f"ERROR: Dataset store not ready at '{settings.db_path}'. "
            "Run `python scripts/build_dataset.py` first.",
            file=sys.stderr,
        )
        return 1

    llm_client = None if args.offline else build_llm_client(settings)
    mode = "offline-deterministic" if llm_client is None else f"{settings.llm_provider}:{settings.llm_model}"
    print(f"Running golden-query evaluation (mode={mode}, rows={store.count()})...")

    report = run_evaluation(store, settings, llm_client)

    print("\n--- Case Results ---")
    for case in report["cases"]:
        status = "PASS" if case["passed"] else "FAIL"
        print(
            f"[{status}] {case['case_id']} | matched={case['matched']} returned={case['returned']} "
            f"relaxed={case['relaxed_constraints']} fallback={case['used_fallback']} "
            f"tokens={case['total_tokens']} latency={case['latency_ms']}ms | top={case['top_names']}"
        )
        for violation in case["violations"]:
            print(f"       -> VIOLATION: {violation}")

    print("\n--- Summary ---")
    print(f"Passed:       {report['passed_cases']} / {report['total_cases']}")
    print(f"p50 latency:  {report['p50_latency_ms']} ms")
    print(f"p95 latency:  {report['p95_latency_ms']} ms")
    print(f"LLM calls:    {report['llm_calls']} (fallbacks: {report['fallback_count']})")
    print(f"Total tokens: {report['total_tokens']}")

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"Report written to: {args.output}")

    return 0 if report["failed_cases"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
