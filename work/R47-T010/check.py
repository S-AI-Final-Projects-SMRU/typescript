#!/usr/bin/env python3
"""Verification script for R47-T010 (all-your-base)."""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_DIR = REPO_ROOT / "exercises" / "practice" / "all-your-base"
RESULTS_PATH = Path(__file__).resolve().parent / "results.json"

SELECTED_CASES = [
    {
        "name": "single bit one to decimal",
        "digits": [1],
        "inputBase": 2,
        "outputBase": 10,
        "expected": [1],
    },
    {
        "name": "binary to single decimal",
        "digits": [1, 0, 1],
        "inputBase": 2,
        "outputBase": 10,
        "expected": [5],
    },
    {
        "name": "single decimal to binary",
        "digits": [5],
        "inputBase": 10,
        "outputBase": 2,
        "expected": [1, 0, 1],
    },
]


def get_tool_version(cmd: list[str]) -> str:
    """Return stripped stdout/stderr version string or an unavailable marker."""
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False,
        )
        out = (proc.stdout or proc.stderr).strip()
        if proc.returncode == 0 and out:
            return out.splitlines()[0]
        return f"unavailable (exit {proc.returncode}: {out})"
    except (FileNotFoundError, PermissionError) as exc:
        return f"not available ({exc})"


def parse_jest_tests_summary(output: str) -> dict[str, int] | None:
    """Parse Jest's 'Tests: ...' summary line into counts."""
    ansi_re = re.compile(r"\x1b\[[0-9;]*m")
    clean = ansi_re.sub("", output)
    match = None
    for m in re.finditer(r"^Tests:\s+(.+)$", clean, flags=re.MULTILINE):
        match = m
    if not match:
        return None

    summary_text = match.group(1)
    counts = {"passed": 0, "failed": 0, "skipped": 0, "total": 0}
    for part in summary_text.split(","):
        part = part.strip()
        m_part = re.match(r"^(\d+)\s+(passed|failed|skipped|todo|total)$", part)
        if not m_part:
            continue
        val = int(m_part.group(1))
        key = m_part.group(2)
        if key in counts:
            counts[key] = val
    if counts["total"] == 0 and (
        counts["passed"] > 0 or counts["failed"] > 0 or counts["skipped"] > 0
    ):
        return None
    return counts


def main() -> int:
    config_path = EXERCISE_DIR / ".meta" / "config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    files_cfg = config["files"]

    solution_rel = Path(files_cfg["solution"][0])
    test_rel = Path(files_cfg["test"][0])
    example_rel = Path(files_cfg["example"][0])

    orig_stub_path = EXERCISE_DIR / solution_rel
    orig_stub_before = orig_stub_path.read_text(encoding="utf-8")

    pkg_json = json.loads((EXERCISE_DIR / "package.json").read_text(encoding="utf-8"))
    test_script = pkg_json["scripts"]["test"]
    cmd = shlex.split(test_script)

    tool_versions = {
        "python": sys.version.split()[0],
        "node": get_tool_version(["node", "--version"]),
        "corepack": get_tool_version(["corepack", "--version"]),
        "yarn": get_tool_version(["corepack", "yarn", "--version"]),
    }

    errors: list[str] = []
    stdout_text = ""
    stderr_text = ""
    returncode: int | None = None
    expected_count = 0
    counts: dict[str, int] | None = None
    selected_case_results: list[dict[str, object]] = []
    actual_outputs: list[object] = [None] * len(SELECTED_CASES)

    with tempfile.TemporaryDirectory(prefix="r47_t010_") as tmp_dir:
        tmp_exercise = Path(tmp_dir) / "all-your-base"
        shutil.copytree(EXERCISE_DIR, tmp_exercise)

        tmp_solution = tmp_exercise / solution_rel
        tmp_example = tmp_exercise / example_rel
        tmp_test = tmp_exercise / test_rel

        shutil.copyfile(tmp_example, tmp_solution)

        test_src = tmp_test.read_text(encoding="utf-8")
        enabled_test_src = re.sub(r"\bxit\(", "it(", test_src)
        enabled_test_src = re.sub(r"\bxtest\(", "test(", enabled_test_src)
        tmp_test.write_text(enabled_test_src, encoding="utf-8")

        expected_count = len(re.findall(r"\b(?:it|test)\(", enabled_test_src))
        if expected_count == 0:
            errors.append("Found 0 test cases in temporary test file.")

        env = os.environ.copy()
        env["CI"] = "true"
        env["JEST_WATCH"] = "false"

        try:
            install_proc = subprocess.run(
                ["corepack", "yarn", "install", "--no-immutable"],
                cwd=tmp_exercise,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            if install_proc.returncode != 0:
                returncode = install_proc.returncode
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
                returncode = proc.returncode
                stdout_text = proc.stdout
                stderr_text = proc.stderr

                probe_js = (
                    f"import {{ convert }} from './{solution_rel.as_posix()}';\n"
                    f"const cases = {json.dumps(SELECTED_CASES)};\n"
                    "const out = cases.map(c => convert(c.digits, c.inputBase, c.outputBase));\n"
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
                if probe_proc.returncode != 0:
                    errors.append(
                        f"Actual-output probe failed (exit {probe_proc.returncode}): {probe_proc.stderr.strip()}"
                    )
                    actual_outputs = [None] * len(SELECTED_CASES)
                else:
                    actual_outputs = json.loads(probe_proc.stdout.strip().splitlines()[-1])
        except (FileNotFoundError, PermissionError, json.JSONDecodeError) as exc:
            returncode = 127
            stderr_text = str(exc)
            errors.append(f"Failed to execute test command {cmd!r}: {exc}")
            actual_outputs = [None] * len(SELECTED_CASES)

    combined_output = f"{stdout_text}\n{stderr_text}"

    if returncode != 0:
        errors.append(f"Test runner exited with non-zero code: {returncode}")

    counts = parse_jest_tests_summary(combined_output)
    if counts is None:
        errors.append("Could not reliably parse Jest 'Tests:' summary from output.")
    else:
        if counts["total"] == 0:
            errors.append("Zero tests executed.")
        if counts["total"] != expected_count:
            errors.append(
                f"Expected {expected_count} total tests, but Jest reported {counts['total']}."
            )
        if counts["failed"] != 0:
            errors.append(f"Jest reported {counts['failed']} failed test(s).")
        if counts["skipped"] != 0:
            errors.append(f"Jest reported {counts['skipped']} skipped test(s).")
        if counts["passed"] != expected_count:
            errors.append(
                f"Expected {expected_count} passed tests, but Jest reported {counts['passed']}."
            )

    ansi_re = re.compile(r"\x1b\[[0-9;]*m")
    clean_output = ansi_re.sub("", combined_output)
    for idx, case in enumerate(SELECTED_CASES):
        case_name = str(case["name"])
        passed_line = bool(
            re.search(rf"[✓✔]\s+{re.escape(case_name)}\b", clean_output)
        )
        actual_val = actual_outputs[idx] if idx < len(actual_outputs) else None
        matches_expected = actual_val == case["expected"]
        if not passed_line:
            errors.append(f"Selected case did not report as passing: {case_name}")
        if not matches_expected:
            errors.append(
                f"Selected case {case_name!r} actual output {actual_val!r} != expected {case['expected']!r}"
            )
        selected_case_results.append(
            {
                "name": case_name,
                "inputs": {
                    "digits": case["digits"],
                    "inputBase": case["inputBase"],
                    "outputBase": case["outputBase"],
                },
                "expected": case["expected"],
                "actual": actual_val,
                "passed": passed_line and matches_expected and returncode == 0,
            }
        )

    orig_stub_after = orig_stub_path.read_text(encoding="utf-8")
    if (
        orig_stub_after != orig_stub_before
        or "Remove this line and implement the function" not in orig_stub_after
    ):
        errors.append("Original learner stub all-your-base.ts was modified or solved.")

    results = {
        "task": "R47-T010",
        "exercise": "all-your-base",
        "verification_status": "passed" if not errors else "failed",
        "command": test_script,
        "exit_code": returncode,
        "expected_test_count": expected_count,
        "counts": counts,
        "selected_cases": selected_case_results,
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

    print(
        f"[PASS] {counts['passed']}/{counts['total']} tests passed (exit code {returncode})."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
