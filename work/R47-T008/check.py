#!/usr/bin/env python3
"""Coursework verification script for R47-T008 (bank-account)."""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True

REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_DIR = REPO_ROOT / "exercises" / "practice" / "bank-account"
RESULTS_PATH = Path(__file__).resolve().parent / "results.json"
COURSE_CHECK_PATH = REPO_ROOT / "tools" / "course_checks" / "r47-t008.py"

NAMED_CASES = [
    {
        "uuid": "983a1528-4ceb-45e5-8257-8ce01aceb5ed",
        "name": "newly opened account has zero balance",
        "ops": ["open"],
        "expected": 0,
    },
    {
        "uuid": "e88d4ec3-c6bf-4752-8e59-5046c44e3ba7",
        "name": "can deposit money",
        "ops": ["open", ["deposit", 100]],
        "expected": 100,
    },
    {
        "uuid": "3d9147d4-63f4-4844-8d2b-1fee2e9a2a0d",
        "name": "can deposit money sequentially",
        "ops": ["open", ["deposit", 100], ["deposit", 50]],
        "expected": 150,
    },
]


def _load_course_check():
    spec = importlib.util.spec_from_file_location("r47_t008_course_check", COURSE_CHECK_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load reusable check module from {COURSE_CHECK_PATH}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    course_check = _load_course_check()
    errors: list[str] = []

    resolved_paths, config_summary, config_errors = course_check.validate_config_files(EXERCISE_DIR)
    errors.extend(config_errors)

    fixture_results, fixture_errors = course_check.run_negative_fixtures(EXERCISE_DIR)
    errors.extend(fixture_errors)

    if not resolved_paths["solution"] or not resolved_paths["test"] or not resolved_paths["example"]:
        errors.append("Cannot proceed without resolved solution, test, and example paths.")
        for err in errors:
            print(f"[FAIL] {err}", file=sys.stderr)
        return 1

    solution_rel = resolved_paths["solution"][0]
    test_rel = resolved_paths["test"][0]
    example_rel = resolved_paths["example"][0]

    orig_stub_path = EXERCISE_DIR / solution_rel
    stub_hash_before = course_check.sha256_file(orig_stub_path)

    pkg_json = json.loads((EXERCISE_DIR / "package.json").read_text(encoding="utf-8"))
    test_script = pkg_json["scripts"]["test"]
    cmd = shlex.split(test_script)

    tool_versions = {
        "python": sys.version.split()[0],
        "node": course_check.get_tool_version(["node", "--version"]),
        "corepack": course_check.get_tool_version(["corepack", "--version"]),
        "yarn": course_check.get_tool_version(["corepack", "yarn", "--version"]),
    }

    commands_executed: list[dict[str, object]] = []
    stdout_text = ""
    stderr_text = ""
    test_exit_code: int | None = None
    expected_test_count = 0
    counts: dict[str, int] | None = None
    probe_outputs: list[int | None] = [None] * len(NAMED_CASES)

    with tempfile.TemporaryDirectory(prefix="r47_t008_") as tmp_dir:
        tmp_exercise = Path(tmp_dir) / EXERCISE_DIR.name
        shutil.copytree(EXERCISE_DIR, tmp_exercise)

        shutil.copyfile(tmp_exercise / example_rel, tmp_exercise / solution_rel)
        tmp_test = tmp_exercise / test_rel
        test_src = tmp_test.read_text(encoding="utf-8")
        enabled_src = re.sub(r"\bxit\(", "it(", test_src)
        enabled_src = re.sub(r"\bxtest\(", "test(", enabled_src)
        tmp_test.write_text(enabled_src, encoding="utf-8")

        expected_test_count = len(re.findall(r"\b(?:it|test)\(", enabled_src))
        if expected_test_count != 15:
            errors.append(f"Expected 15 enabled tests, found {expected_test_count}.")

        env = os.environ.copy()
        env["CI"] = "true"
        env["JEST_WATCH"] = "false"

        install_cmd = ["corepack", "yarn", "install", "--no-immutable"]
        try:
            install_proc = subprocess.run(
                install_cmd,
                cwd=tmp_exercise,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            commands_executed.append(
                {"command": " ".join(install_cmd), "exit_code": install_proc.returncode}
            )
            if install_proc.returncode != 0:
                test_exit_code = install_proc.returncode
                stdout_text = install_proc.stdout
                stderr_text = install_proc.stderr
                errors.append(
                    f"Dependency install in temp copy failed with code {install_proc.returncode}"
                )
            else:
                proc = subprocess.run(
                    cmd,
                    cwd=tmp_exercise,
                    env=env,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                test_exit_code = proc.returncode
                stdout_text = proc.stdout
                stderr_text = proc.stderr
                commands_executed.append(
                    {"command": test_script, "exit_code": proc.returncode}
                )

                cases_json = json.dumps([c["ops"] for c in NAMED_CASES])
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
                    "const { BankAccount } = await import(modUrl);\n"
                    f"const cases = {cases_json};\n"
                    "const out = cases.map((ops) => {\n"
                    "  const acct = new BankAccount();\n"
                    "  for (const op of ops) {\n"
                    "    if (op === 'open') acct.open();\n"
                    "    else if (Array.isArray(op) && op[0] === 'deposit') acct.deposit(op[1]);\n"
                    "  }\n"
                    "  return acct.balance;\n"
                    "});\n"
                    "console.log(JSON.stringify(out));\n"
                )
                probe_proc = subprocess.run(
                    ["corepack", "yarn", "node", "--input-type=module", "-e", probe_js],
                    cwd=tmp_exercise,
                    env=env,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                commands_executed.append(
                    {
                        "command": "corepack yarn node --input-type=module -e <ts.transpileModule probe>",
                        "exit_code": probe_proc.returncode,
                    }
                )
                if probe_proc.returncode != 0:
                    errors.append(
                        f"Independent transpileModule probe failed (exit {probe_proc.returncode}): {probe_proc.stderr.strip()}"
                    )
                else:
                    probe_outputs = json.loads(probe_proc.stdout.strip().splitlines()[-1])
        except (FileNotFoundError, PermissionError, json.JSONDecodeError) as exc:
            test_exit_code = 127
            stderr_text = str(exc)
            errors.append(f"Failed to execute command in temporary copy: {exc}")

    combined_output = f"{stdout_text}\n{stderr_text}"
    if test_exit_code != 0:
        errors.append(f"Test runner exited with non-zero code: {test_exit_code}")

    counts = course_check.parse_jest_tests_summary(combined_output)
    if counts is None:
        errors.append("Could not reliably parse Jest 'Tests:' summary from output.")
    else:
        if counts["total"] == 0:
            errors.append("Zero tests executed.")
        if counts["total"] != 15:
            errors.append(f"Expected 15 total tests, but Jest reported {counts['total']}.")
        if counts["failed"] != 0:
            errors.append(f"Jest reported {counts['failed']} failed test(s).")
        if counts["skipped"] != 0:
            errors.append(f"Jest reported {counts['skipped']} skipped test(s).")
        if counts["passed"] != 15:
            errors.append(f"Expected 15 passed tests, but Jest reported {counts['passed']}.")

    ansi_re = re.compile(r"\x1b\[[0-9;]*m")
    clean_output = ansi_re.sub("", combined_output)

    named_case_results: list[dict[str, object]] = []
    for idx, case in enumerate(NAMED_CASES):
        case_name = str(case["name"])
        jest_passed = bool(re.search(rf"[✓✔]\s+{re.escape(case_name)}\b", clean_output))
        if not jest_passed:
            errors.append(f"Jest did not report named case as passing: {case_name}")
        actual_val = probe_outputs[idx] if idx < len(probe_outputs) else None
        probe_matches = actual_val == case["expected"]
        if not probe_matches:
            errors.append(
                f"Reference probe mismatch for {case_name!r}: expected {case['expected']!r}, got {actual_val!r}"
            )
        named_case_results.append(
            {
                "uuid": case["uuid"],
                "name": case_name,
                "ops": case["ops"],
                "expected": case["expected"],
                "actual": actual_val,
                "jest_passed": jest_passed,
                "probe_matches": probe_matches,
            }
        )

    stub_hash_after = course_check.sha256_file(orig_stub_path)
    stub_text_after = orig_stub_path.read_text(encoding="utf-8")
    if stub_hash_before != stub_hash_after or "Remove this line and implement the function" not in stub_text_after:
        errors.append("Original learner stub was modified or solved.")

    results = {
        "task": "R47-T008",
        "exercise": "bank-account",
        "verification_status": "passed" if not errors else "failed",
        "metadata_validation": config_summary,
        "negative_fixtures": fixture_results,
        "commands_executed": commands_executed,
        "exit_code": test_exit_code,
        "expected_test_count": expected_test_count,
        "counts": counts,
        "named_cases": named_case_results,
        "learner_stub": {
            "path": str(orig_stub_path.relative_to(REPO_ROOT)),
            "sha256_before": stub_hash_before,
            "sha256_after": stub_hash_after,
            "unchanged": stub_hash_before == stub_hash_after,
        },
        "tool_versions": tool_versions,
        "errors": errors,
        "stdout": stdout_text,
        "stderr": stderr_text,
    }

    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_PATH.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")

    if errors:
        for err in errors:
            print(f"[FAIL] {err}", file=sys.stderr)
        return 1

    print(f"[PASS] {counts['passed']}/{counts['total']} tests passed (exit code {test_exit_code}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
