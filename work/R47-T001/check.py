#!/usr/bin/env python3
"""Verification script for R47-T001 (square-root)."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_DIR = REPO_ROOT / "exercises" / "practice" / "square-root"
RESULTS_PATH = Path(__file__).resolve().parent / "results.json"

EXPECTED_CASES = [
    {"uuid": "9b748478-7b0a-490c-b87a-609dacf631fd", "name": "root of 1", "input": 1, "expected": 1},
    {"uuid": "7d3aa9ba-9ac6-4e93-a18b-2e8b477139bb", "name": "root of 4", "input": 4, "expected": 2},
    {"uuid": "6624aabf-3659-4ae0-a1c8-25ae7f33c6ef", "name": "root of 25", "input": 25, "expected": 5},
    {"uuid": "93beac69-265e-4429-abb1-94506b431f81", "name": "root of 81", "input": 81, "expected": 9},
    {"uuid": "fbddfeda-8c4f-4bc4-87ca-6991af35360e", "name": "root of 196", "input": 196, "expected": 14},
    {"uuid": "c03d0532-8368-4734-a8e0-f96a9eb7fc1d", "name": "root of 65025", "input": 65025, "expected": 255},
]

SELECTED_UUIDS = [
    "9b748478-7b0a-490c-b87a-609dacf631fd",
    "7d3aa9ba-9ac6-4e93-a18b-2e8b477139bb",
    "6624aabf-3659-4ae0-a1c8-25ae7f33c6ef",
]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def get_tool_version(cmd: list[str]) -> str:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        out = (proc.stdout or proc.stderr).strip()
        if proc.returncode == 0 and out:
            return out.splitlines()[0]
        return f"unavailable (exit {proc.returncode}: {out})"
    except (FileNotFoundError, PermissionError) as exc:
        return f"not available ({exc})"


def parse_jest_tests_summary(output: str) -> dict[str, int] | None:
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
    errors: list[str] = []

    config_path = EXERCISE_DIR / ".meta" / "config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    files_cfg = config["files"]

    solution_rel = Path(files_cfg["solution"][0])
    test_rel = Path(files_cfg["test"][0])
    example_rel = Path(files_cfg["example"][0])

    orig_stub_path = EXERCISE_DIR / solution_rel
    stub_hash_before = sha256_file(orig_stub_path)

    tests_toml_path = EXERCISE_DIR / ".meta" / "tests.toml"
    toml_valid = False
    toml_data: dict[str, dict[str, object]] = {}
    included_count = 0
    excluded_count = 0

    try:
        toml_data = tomllib.loads(tests_toml_path.read_text(encoding="utf-8"))
        toml_valid = True
    except tomllib.TOMLDecodeError as exc:
        errors.append(f"Failed to parse {tests_toml_path}: {exc}")

    uuid_mappings: list[dict[str, object]] = []
    if toml_valid:
        for case in EXPECTED_CASES:
            uid = str(case["uuid"])
            entry = toml_data.get(uid)
            if not isinstance(entry, dict):
                errors.append(f"Missing UUID in tests.toml: {uid}")
                continue
            is_included = bool(entry.get("include", True))
            if is_included:
                included_count += 1
            else:
                excluded_count += 1
            if uid in SELECTED_UUIDS:
                comment = entry.get("comment")
                if not isinstance(comment, str) or not comment.strip():
                    errors.append(f"Missing non-empty 'comment' rationale for UUID: {uid}")
            uuid_mappings.append(
                {
                    "uuid": uid,
                    "description": entry.get("description"),
                    "included": is_included,
                    "comment": entry.get("comment"),
                }
            )

        if included_count != 6 or excluded_count != 0:
            errors.append(
                f"Expected 6 included and 0 excluded in tests.toml, got {included_count} included and {excluded_count} excluded."
            )

    pkg_json = json.loads((EXERCISE_DIR / "package.json").read_text(encoding="utf-8"))
    test_script = pkg_json["scripts"]["test"]
    cmd = shlex.split(test_script)

    tool_versions = {
        "python": sys.version.split()[0],
        "node": get_tool_version(["node", "--version"]),
        "corepack": get_tool_version(["corepack", "--version"]),
        "yarn": get_tool_version(["corepack", "yarn", "--version"]),
    }

    commands_executed: list[dict[str, object]] = []
    stdout_text = ""
    stderr_text = ""
    test_exit_code: int | None = None
    expected_test_count = 0
    counts: dict[str, int] | None = None
    probe_outputs: list[int | None] = [None] * len(EXPECTED_CASES)

    with tempfile.TemporaryDirectory(prefix="r47_t001_") as tmp_dir:
        tmp_exercise = Path(tmp_dir) / "square-root"
        shutil.copytree(EXERCISE_DIR, tmp_exercise)

        tmp_solution = tmp_exercise / solution_rel
        tmp_example = tmp_exercise / example_rel
        tmp_test = tmp_exercise / test_rel

        shutil.copyfile(tmp_example, tmp_solution)

        test_src = tmp_test.read_text(encoding="utf-8")
        enabled_test_src = re.sub(r"\bxit\(", "it(", test_src)
        enabled_test_src = re.sub(r"\bxtest\(", "test(", enabled_test_src)
        tmp_test.write_text(enabled_test_src, encoding="utf-8")

        expected_test_count = len(re.findall(r"\b(?:it|test)\(", enabled_test_src))
        if expected_test_count != 6:
            errors.append(f"Expected 6 tests in temporary test file, found {expected_test_count}.")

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

                inputs_json = json.dumps([c["input"] for c in EXPECTED_CASES])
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
                    "const { squareRoot } = await import(modUrl);\n"
                    f"const inputs = {inputs_json};\n"
                    "console.log(JSON.stringify(inputs.map((n) => squareRoot(n))));\n"
                )
                probe_cmd = ["corepack", "yarn", "node", "--input-type=module", "-e", probe_js]
                probe_proc = subprocess.run(
                    probe_cmd,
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

    counts = parse_jest_tests_summary(combined_output)
    if counts is None:
        errors.append("Could not reliably parse Jest 'Tests:' summary from output.")
    else:
        if counts["total"] == 0:
            errors.append("Zero tests executed.")
        if counts["total"] != 6:
            errors.append(f"Expected 6 total tests, but Jest reported {counts['total']}.")
        if counts["failed"] != 0:
            errors.append(f"Jest reported {counts['failed']} failed test(s).")
        if counts["skipped"] != 0:
            errors.append(f"Jest reported {counts['skipped']} skipped test(s).")
        if counts["passed"] != 6:
            errors.append(f"Expected 6 passed tests, but Jest reported {counts['passed']}.")

    ansi_re = re.compile(r"\x1b\[[0-9;]*m")
    clean_output = ansi_re.sub("", combined_output)

    case_results: list[dict[str, object]] = []
    for idx, case in enumerate(EXPECTED_CASES):
        case_name = str(case["name"])
        jest_passed = bool(re.search(rf"[✓✔]\s+{re.escape(case_name)}\b", clean_output))
        if not jest_passed:
            errors.append(f"Jest did not report case as passing: {case_name}")
        actual_val = probe_outputs[idx] if idx < len(probe_outputs) else None
        probe_matches = actual_val == case["expected"]
        if not probe_matches:
            errors.append(
                f"Reference probe mismatch for {case_name!r} (input={case['input']}): expected {case['expected']!r}, got {actual_val!r}"
            )
        case_results.append(
            {
                "uuid": case["uuid"],
                "name": case_name,
                "input": case["input"],
                "expected": case["expected"],
                "actual": actual_val,
                "jest_passed": jest_passed,
                "probe_matches": probe_matches,
            }
        )

    stub_hash_after = sha256_file(orig_stub_path)
    stub_text_after = orig_stub_path.read_text(encoding="utf-8")
    if stub_hash_before != stub_hash_after or "Remove this line and implement the function" not in stub_text_after:
        errors.append("Original learner stub square-root.ts was modified or solved.")

    results = {
        "task": "R47-T001",
        "exercise": "square-root",
        "verification_status": "passed" if not errors else "failed",
        "toml_validation": {
            "valid": toml_valid,
            "before": {"included": 6, "excluded": 0},
            "after": {"included": included_count, "excluded": excluded_count},
            "uuid_mappings": uuid_mappings,
        },
        "commands_executed": commands_executed,
        "exit_code": test_exit_code,
        "expected_test_count": expected_test_count,
        "counts": counts,
        "cases": case_results,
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
