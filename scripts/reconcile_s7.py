"""Offline audit of original and retry JSONL; never constructs an LLM client."""

import argparse
import hashlib
import json
from math import comb
from pathlib import Path

from skillevo.experiment import summarize
from skillevo.experiment_retry import reconcile, task_key
from skillevo.experiment_runtime import atomic_json
from skillevo.runlog import read_task_runs


def audit(source: Path, retry: Path | None = None, compare: Path | None = None):
    originals = tuple(read_task_runs(source))
    retries = tuple(read_task_runs(retry)) if retry is not None else ()
    effective, report = reconcile(originals, retries)
    report["limitations"] = [
        "Offline reconciliation verifies observable TaskRun metadata, not missing snapshot/stage files.",
        "Historical null code/environment versions cannot be reconstructed from these logs.",
        "Retry-adjusted outcomes do not repair unequal learning histories or prior test-set feedback.",
    ]
    paths = [source] + ([retry] if retry is not None else [])
    if compare is not None:
        comparison = tuple(read_task_runs(compare))
        reconcile(comparison, ())  # Reject duplicates/empty input before pairing.
        indexed = {task_key(run): run for run in comparison}
        if set(indexed) != {task_key(run) for run in effective}:
            raise ValueError("Comparison requires the same task/seed set")
        table = {"both_success": 0, "both_failure": 0, "source_only": 0, "compare_only": 0}
        for run in effective:
            other = indexed[task_key(run)]
            if other.task != run.task:
                raise ValueError("Comparison TaskSpecs differ")
            a, b = run.result.success, other.result.success
            key = "both_success" if a and b else "source_only" if a else "compare_only" if b else "both_failure"
            table[key] += 1
        n = table["source_only"] + table["compare_only"]
        tail = min(table["source_only"], table["compare_only"])
        report["comparison"] = {"summary": summarize(comparison), "paired": table,
                                "exact_two_sided_p": min(1.0, 2 * sum(comb(n, k) for k in range(tail + 1)) / 2**n)}
        paths.append(compare)
    report["raw_files_sha256"] = {
        file.as_posix(): hashlib.sha256(file.read_bytes()).hexdigest()
        for directory in paths
        for file in sorted(directory.glob("*/run.jsonl"))
    }
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--retry", type=Path)
    parser.add_argument("--compare", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    for source in (args.source, args.retry, args.compare):
        if source is not None and args.out.resolve().is_relative_to(source.resolve()):
            parser.error("Audit output must not be inside a raw source directory")
    if args.out.exists():
        parser.error("Output already exists; choose a new audit path")
    report = audit(args.source, args.retry, args.compare)
    atomic_json(args.out, report)
    print(json.dumps({key: report[key] for key in ("original_summary", "retry_summary", "summary", "termination")},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
