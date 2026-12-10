#!/usr/bin/env python3
"""Coursework verification script for R47-T002 (rotational-cipher)."""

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
EXERCISE_DIR = REPO_ROOT / "exercises" / "practice" / "rotational-cipher"
RESULTS_PATH = Path(__file__).resolve().parent / "results.json"
COURSE_CHECK_PATH = REPO_ROOT / "tools" / "course_checks" / "r47-t002.py"


def _load_course_check():
    spec = importlib.util.spec_from_file_location("r47_t002_course_check", COURSE_CHECK_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load reusable check module from {COURSE_CHECK_PATH}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ANCHOR_CASES = [
    {
        "uuid": "7ee352c6-e6b0-4930-b903-d09943ecb8f5",
        "name": "rotate a by 1",
        "text": "a",
        "shiftBy": 1,
        "expected": "b",
    },
    {
        "uuid": "edf0a733-4231-4594-a5ee-46a4009ad764",
        "name": "rotate a by 26, same output as input",
        "text": "a",
        "shiftBy": 26,
        "expected": "a",
    },
    {
        "uuid": "74e58a38-e484-43f1-9466-877a7515e10f",
        "name": "rotate a by 0, same output as input",
        "text": "a",
        "shiftBy": 0,
        "expected": "a",
    },
]


def main() -> int:
    course_check = _load_course_check()
    errors: list[str] = []

    config_path = EXERCISE_DIR / ".meta" / "config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    files_cfg = config["files"]

    solution_rel = Path(files_cfg["solution"][0])
    test_rel = Path(files_cfg["test"][0])
    example_rel = Path(files_cfg["example"][0])

    orig_stub_path = EXERCISE_DIR / solution_rel
    stub_hash_before = course_check.sha256_file(orig_stub_path)

    toml_summary, toml_errors = course_check.validate_toml_and_tests(EXERCISE_DIR)
    errors.extend(toml_errors)

    sync_result, sync_errors = course_check.run_two_copy_sync_check(test_rel)
    errors.extend(sync_errors)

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
    probe_outputs: list[str | None] = [None] * len(ANCHOR_CASES)

    with tempfile.TemporaryDirectory(prefix="r47_t002_test_") as tmp_dir:
        tmp_exercise = Path(tmp_dir) / "rotational-cipher"
        shutil.copytree(EXERCISE_DIR, tmp_exercise)

        shutil.copyfile(tmp_exercise / example_rel, tmp_exercise / solution_rel)
        tmp_test = tmp_exercise / test_rel
        test_src = tmp_test.read_text(encoding="utf-8")
        enabled_src = re.sub(r"\bxit\(", "it(", test_src)
        enabled_src = re.sub(r"\bxtest\(", "test(", enabled_src)
        tmp_test.write_text(enabled_src, encoding="utf-8")

        expected_test_count = len(course_check.extract_jest_case_names(enabled_src))
        if expected_test_count != 10:
            errors.append(f"Expected 10 enabled tests, found {expected_test_count}.")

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

                cases_json = json.dumps(
                    [{"text": c["text"], "shiftBy": c["shiftBy"]} for c in ANCHOR_CASES]
                )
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
                    "const { rotate } = await import(modUrl);\n"
                    f"const cases = {cases_json};\n"
                    "console.log(JSON.stringify(cases.map((c) => rotate(c.text, c.shiftBy))));\n"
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
        if counts["total"] != 10:
            errors.append(f"Expected 10 total tests, but Jest reported {counts['total']}.")
        if counts["failed"] != 0:
            errors.append(f"Jest reported {counts['failed']} failed test(s).")
        if counts["skipped"] != 0:
            errors.append(f"Jest reported {counts['skipped']} skipped test(s).")
        if counts["passed"] != 10:
            errors.append(f"Expected 10 passed tests, but Jest reported {counts['passed']}.")

    ansi_re = re.compile(r"\x1b\[[0-9;]*m")
    clean_output = ansi_re.sub("", combined_output)

    anchor_results: list[dict[str, object]] = []
    for idx, case in enumerate(ANCHOR_CASES):
        case_name = str(case["name"])
        jest_passed = bool(re.search(rf"[✓✔]\s+{re.escape(case_name)}\b", clean_output))
        if not jest_passed:
            errors.append(f"Jest did not report anchor case as passing: {case_name}")
        actual_val = probe_outputs[idx] if idx < len(probe_outputs) else None
        probe_matches = actual_val == case["expected"]
        if not probe_matches:
            errors.append(
                f"Reference probe mismatch for {case_name!r}: expected {case['expected']!r}, got {actual_val!r}"
            )
        anchor_results.append(
            {
                "uuid": case["uuid"],
                "name": case_name,
                "inputs": {"text": case["text"], "shiftBy": case["shiftBy"]},
                "expected": case["expected"],
                "actual": actual_val,
                "jest_passed": jest_passed,
                "probe_matches": probe_matches,
            }
        )

    stub_hash_after = course_check.sha256_file(orig_stub_path)
    stub_text_after = orig_stub_path.read_text(encoding="utf-8")
    if stub_hash_before != stub_hash_after or "Remove this line and implement the function" not in stub_text_after:
        errors.append("Original learner stub rotational-cipher.ts was modified or solved.")

    results = {
        "task": "R47-T002",
        "exercise": "rotational-cipher",
        "verification_status": "passed" if not errors else "failed",
        "toml_validation": {
            "valid": toml_summary["toml_valid"],
            "total_uuids": toml_summary["total_uuids"],
            "uuid_mappings": toml_summary["uuid_mappings"],
        },
        "sync_and_route_verification": {
            **sync_result,
            "missing_canonical_cases": toml_summary["missing_canonical_cases"],
            "extra_test_cases": toml_summary["extra_test_cases"],
        },
        "tstyche_status": toml_summary["tstyche_status"],
        "commands_executed": commands_executed,
        "exit_code": test_exit_code,
        "expected_test_count": expected_test_count,
        "counts": counts,
        "anchor_cases": anchor_results,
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
