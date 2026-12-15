#!/usr/bin/env python3
"""Coursework verification script for R47-T009 (two-fer)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True

REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_DIR = REPO_ROOT / "exercises" / "practice" / "two-fer"
RESULTS_PATH = Path(__file__).resolve().parent / "results.json"
COURSE_CHECK_PATH = REPO_ROOT / "tools" / "course_checks" / "r47-t009.py"

NAMED_CASES = [
    {"name": "no name given", "arg": None, "expected": "One for you, one for me."},
    {"name": "a name given", "arg": "Alice", "expected": "One for Alice, one for me."},
    {"name": "another name given", "arg": "Bob", "expected": "One for Bob, one for me."},
]


def _load_course_check():
    spec = importlib.util.spec_from_file_location("r47_t009_course_check", COURSE_CHECK_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load reusable check module from {COURSE_CHECK_PATH}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    cc = _load_course_check()
    checker_errors: list[str] = []

    paths, path_errors = cc.resolve_config_paths(EXERCISE_DIR)
    checker_errors.extend(path_errors)
    if path_errors:
        for err in checker_errors:
            print(f"[FAIL] {err}", file=sys.stderr)
        return 1

    solution_rel = paths["solution"]
    example_rel = paths["example"]
    ref_source = (EXERCISE_DIR / example_rel).read_text(encoding="utf-8")
    failing_source = "export function twoFer(_name = 'you'): string {\n  return 'One for nobody, one for me.'\n}\n"

    cases_json = json.dumps([{"arg": c["arg"]} for c in NAMED_CASES])
    probe_js = (
        "import fs from 'node:fs';\n"
        "import { createRequire } from 'node:module';\n"
        "const require = createRequire(import.meta.url);\n"
        "const ts = require('typescript');\n"
        f"const src = fs.readFileSync('{solution_rel.as_posix()}', 'utf8');\n"
        "const transpiled = ts.transpileModule(src, {\n"
        "  compilerOptions: { module: ts.ModuleKind.ES2020, target: ts.ScriptTarget.ES2020 }\n"
        "}).outputText;\n"
        "const modUrl = 'data:text/javascript;base64,' + Buffer.from(transpiled, 'utf8').toString('base64');\n"
        "const { twoFer } = await import(modUrl);\n"
        f"const cases = {cases_json};\n"
        "console.log(JSON.stringify(cases.map((c) => (c.arg === null ? twoFer() : twoFer(c.arg)))));\n"
    )

    real_run = cc.run_isolated_suite(
        "real_reference",
        ref_source,
        cc.enable_all_tests,
        paths,
        EXERCISE_DIR,
        extra_probe_js=probe_js,
    )
    failing_run = cc.run_isolated_suite(
        "failing_reference",
        failing_source,
        cc.enable_all_tests,
        paths,
        EXERCISE_DIR,
    )
    empty_run = cc.run_isolated_suite(
        "empty_test_selection",
        ref_source,
        cc.empty_test_selection,
        paths,
        EXERCISE_DIR,
    )

    # 1. Evaluate real_reference scenario
    real_counts = real_run["counts"]
    real_probe_vals = real_run["probe_result"] if isinstance(real_run["probe_result"], list) else []
    named_results: list[dict[str, object]] = []
    probes_ok = len(real_probe_vals) == len(NAMED_CASES)
    for idx, case in enumerate(NAMED_CASES):
        actual = real_probe_vals[idx] if idx < len(real_probe_vals) else None
        matched = actual == case["expected"]
        if not matched:
            probes_ok = False
        named_results.append(
            {
                "name": case["name"],
                "input": case["arg"],
                "expected": case["expected"],
                "actual": actual,
                "matches_expected": matched,
            }
        )

    real_passed = (
        not real_run["unexpected_errors"]
        and real_run["child_exit_code"] == 0
        and isinstance(real_counts, dict)
        and real_counts["total"] == 3
        and real_counts["passed"] == 3
        and real_counts["failed"] == 0
        and real_counts["skipped"] == 0
        and probes_ok
        and real_run["hashes_unchanged"]
        and real_run["cleaned_up"]
    )
    if not real_passed:
        checker_errors.append("real_reference scenario did not meet expected 3/3 pass outcome.")

    # 2. Evaluate failing_reference scenario (expected: non-zero exit & 3 failed tests)
    failing_counts = failing_run["counts"]
    failing_passed = (
        not failing_run["unexpected_errors"]
        and failing_run["child_exit_code"] is not None
        and failing_run["child_exit_code"] != 0
        and isinstance(failing_counts, dict)
        and failing_counts["total"] == 3
        and failing_counts["failed"] == 3
        and failing_run["hashes_unchanged"]
        and failing_run["cleaned_up"]
    )
    if not failing_passed:
        checker_errors.append("failing_reference scenario did not propagate failure as expected.")

    # 3. Evaluate empty_test_selection scenario (expected: Jest reports 0 total tests & runner rejects it)
    empty_counts = empty_run["counts"]
    zero_test_detected = isinstance(empty_counts, dict) and empty_counts["total"] == 0
    empty_passed = (
        not empty_run["unexpected_errors"]
        and zero_test_detected
        and empty_run["hashes_unchanged"]
        and empty_run["cleaned_up"]
    )
    if not empty_passed:
        checker_errors.append("empty_test_selection scenario did not detect zero-test run as expected.")

    tool_versions = {
        "python": sys.version.split()[0],
        "node": cc.get_tool_version(["node", "--version"]),
        "corepack": cc.get_tool_version(["corepack", "--version"]),
        "yarn": cc.get_tool_version(["corepack", "yarn", "--version"]),
    }

    overall_passed = real_passed and failing_passed and empty_passed and not checker_errors

    results = {
        "task": "R47-T009",
        "exercise": "two-fer",
        "verification_status": "passed" if overall_passed else "failed",
        "resolved_paths": {k: v.as_posix() for k, v in paths.items()},
        "named_cases": named_results,
        "scenarios": {
            "real_reference": {
                "expected_outcome": "exit 0 and 3/3 tests passing",
                "scenario_passed": real_passed,
                **real_run,
            },
            "failing_reference": {
                "expected_outcome": "non-zero exit code and 3 failed tests propagated",
                "scenario_passed": failing_passed,
                **failing_run,
            },
            "empty_test_selection": {
                "expected_outcome": "0 total tests reported in Jest JSON and rejected by runner",
                "zero_test_rejected": zero_test_detected,
                "scenario_passed": empty_passed,
                **empty_run,
            },
        },
        "tool_versions": tool_versions,
        "checker_errors": checker_errors,
    }

    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_PATH.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")

    if not overall_passed:
        for err in checker_errors:
            print(f"[FAIL] {err}", file=sys.stderr)
        return 1

    print(
        f"[PASS] real_reference={real_counts['passed']}/{real_counts['total']} (exit 0); "
        f"failing_reference propagated (exit {failing_run['child_exit_code']}, {failing_counts['failed']} failed); "
        f"empty_test_selection rejected (total={empty_counts['total']})."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
