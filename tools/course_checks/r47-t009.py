#!/usr/bin/env python3
"""Reusable isolated runner and metadata validator for R47-T009 (two-fer)."""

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
from pathlib import Path
from typing import Callable

sys.dont_write_bytecode = True

REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_DIR = REPO_ROOT / "exercises" / "practice" / "two-fer"

PROTECTED_FILES = [
    Path("two-fer.ts"),
    Path("two-fer.test.ts"),
    Path(".meta/config.json"),
    Path(".meta/proof.ci.ts"),
    Path(".meta/tests.toml"),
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


def snapshot_exercise_hashes(exercise_dir: Path = EXERCISE_DIR) -> dict[str, str]:
    return {
        rel.as_posix(): sha256_file(exercise_dir / rel)
        for rel in PROTECTED_FILES
    }


def resolve_config_paths(
    exercise_dir: Path = EXERCISE_DIR,
) -> tuple[dict[str, Path], list[str]]:
    errors: list[str] = []
    resolved: dict[str, Path] = {}

    config_path = exercise_dir / ".meta" / "config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    files_obj = config.get("files")
    if not isinstance(files_obj, dict):
        return resolved, ["Missing or invalid 'files' object in .meta/config.json"]

    base_resolved = exercise_dir.resolve()
    for key in ("solution", "test", "example"):
        entries = files_obj.get(key)
        if not isinstance(entries, list) or not entries:
            errors.append(f"Missing or empty files.{key} in .meta/config.json")
            continue
        raw = entries[0]
        rel = Path(str(raw))
        if rel.is_absolute() or ".." in rel.parts:
            errors.append(f"Rejected absolute or parent-traversal path in files.{key}: {raw!r}")
            continue
        candidate = (exercise_dir / rel).resolve()
        if not candidate.is_relative_to(base_resolved) or not candidate.is_file():
            errors.append(f"Declared file in files.{key} missing or outside exercise: {raw!r}")
            continue
        resolved[key] = rel

    return resolved, errors


def enable_all_tests(test_src: str) -> str:
    out = re.sub(r"\bxdescribe\(", "describe(", test_src)
    out = re.sub(r"\bxit\(", "it(", out)
    out = re.sub(r"\bxtest\(", "test(", out)
    return out


def empty_test_selection(test_src: str) -> str:
    return (
        "import { describe } from '@jest/globals'\n\n"
        "describe('TwoFer', () => {\n"
        "  // Intentionally empty test selection for zero-test guard verification\n"
        "})\n"
    )


def run_isolated_suite(
    scenario_name: str,
    reference_source: str,
    test_transform: Callable[[str], str],
    paths: dict[str, Path],
    exercise_dir: Path = EXERCISE_DIR,
    extra_probe_js: str | None = None,
) -> dict[str, object]:
    """Run package.json test script once in an isolated temp copy, capturing Jest JSON."""
    hashes_before = snapshot_exercise_hashes(exercise_dir)
    unexpected_errors: list[str] = []
    commands_executed: list[dict[str, object]] = []
    stdout_text = ""
    stderr_text = ""
    child_exit_code: int | None = None
    jest_counts: dict[str, int] | None = None
    assertion_results: list[dict[str, object]] = []
    probe_result: object = None
    tmp_path_record: Path | None = None

    solution_rel = paths["solution"]
    test_rel = paths["test"]

    with tempfile.TemporaryDirectory(prefix=f"r47_t009_{scenario_name}_") as tmp_dir:
        tmp_path_record = Path(tmp_dir)
        tmp_exercise = tmp_path_record / exercise_dir.name
        shutil.copytree(exercise_dir, tmp_exercise)

        (tmp_exercise / solution_rel).write_text(reference_source, encoding="utf-8")

        tmp_test = tmp_exercise / test_rel
        tmp_test.write_text(
            test_transform(tmp_test.read_text(encoding="utf-8")),
            encoding="utf-8",
        )

        # Modify temp copy's package.json only so the primary `test` script emits
        # structured JSON in a single Jest invocation without running Jest twice.
        tmp_pkg_path = tmp_exercise / "package.json"
        tmp_pkg = json.loads(tmp_pkg_path.read_text(encoding="utf-8"))
        test_script = tmp_pkg["scripts"]["test"]
        tmp_pkg["scripts"]["test:implementation"] = (
            f"{tmp_pkg['scripts']['test:implementation']} --json --outputFile=jest-results.json"
        )
        tmp_pkg_path.write_text(json.dumps(tmp_pkg, indent=2) + "\n", encoding="utf-8")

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
                child_exit_code = install_proc.returncode
                stdout_text = install_proc.stdout
                stderr_text = install_proc.stderr
                unexpected_errors.append(
                    f"[{scenario_name}] Dependency install failed with code {install_proc.returncode}"
                )
            else:
                proc = subprocess.run(
                    shlex.split(test_script),
                    cwd=tmp_exercise,
                    env=env,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                child_exit_code = proc.returncode
                stdout_text = proc.stdout
                stderr_text = proc.stderr
                commands_executed.append(
                    {"command": test_script, "exit_code": proc.returncode}
                )

                jest_json_path = tmp_exercise / "jest-results.json"
                if jest_json_path.is_file():
                    jest_data = json.loads(jest_json_path.read_text(encoding="utf-8"))
                    jest_counts = {
                        "passed": int(jest_data.get("numPassedTests", 0)),
                        "failed": int(jest_data.get("numFailedTests", 0)),
                        "skipped": int(jest_data.get("numPendingTests", 0)),
                        "total": int(jest_data.get("numTotalTests", 0)),
                    }
                    for suite in jest_data.get("testResults", []):
                        for ar in suite.get("assertionResults", []):
                            assertion_results.append(
                                {
                                    "title": ar.get("title"),
                                    "status": ar.get("status"),
                                }
                            )
                else:
                    unexpected_errors.append(
                        f"[{scenario_name}] Missing structured jest-results.json output."
                    )

                if extra_probe_js is not None:
                    probe_proc = subprocess.run(
                        ["corepack", "yarn", "node", "--input-type=module", "-e", extra_probe_js],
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
                        unexpected_errors.append(
                            f"[{scenario_name}] Reference probe failed (exit {probe_proc.returncode}): {probe_proc.stderr.strip()}"
                        )
                    else:
                        probe_result = json.loads(probe_proc.stdout.strip().splitlines()[-1])
        except (FileNotFoundError, PermissionError, json.JSONDecodeError) as exc:
            child_exit_code = 127
            stderr_text = str(exc)
            unexpected_errors.append(f"[{scenario_name}] Runner execution error: {exc}")

    cleaned_up = tmp_path_record is not None and not tmp_path_record.exists()
    if not cleaned_up:
        unexpected_errors.append(f"[{scenario_name}] Temporary directory was not cleaned up.")

    hashes_after = snapshot_exercise_hashes(exercise_dir)
    hashes_unchanged = hashes_before == hashes_after
    if not hashes_unchanged:
        unexpected_errors.append(f"[{scenario_name}] Protected repository file hashes changed!")

    return {
        "scenario": scenario_name,
        "commands_executed": commands_executed,
        "child_exit_code": child_exit_code,
        "counts": jest_counts,
        "assertion_results": assertion_results,
        "probe_result": probe_result,
        "cleaned_up": cleaned_up,
        "hashes_before": hashes_before,
        "hashes_after": hashes_after,
        "hashes_unchanged": hashes_unchanged,
        "unexpected_errors": unexpected_errors,
        "stdout": stdout_text,
        "stderr": stderr_text,
    }


def main() -> int:
    paths, path_errors = resolve_config_paths(EXERCISE_DIR)
    if path_errors:
        for err in path_errors:
            print(f"[FAIL] {err}", file=sys.stderr)
        return 1

    ref_source = (EXERCISE_DIR / paths["example"]).read_text(encoding="utf-8")
    run = run_isolated_suite(
        "real_reference",
        ref_source,
        enable_all_tests,
        paths,
        EXERCISE_DIR,
    )

    counts = run["counts"]
    errors = list(run["unexpected_errors"])
    if run["child_exit_code"] != 0:
        errors.append(f"Expected exit code 0, got {run['child_exit_code']}")
    if not isinstance(counts, dict) or counts["total"] == 0:
        errors.append("Zero-test or missing Jest JSON summary.")
    elif counts["passed"] != 3 or counts["failed"] != 0 or counts["skipped"] != 0 or counts["total"] != 3:
        errors.append(f"Expected 3/3 passing tests, got {counts}")

    if errors:
        for err in errors:
            print(f"[FAIL] {err}", file=sys.stderr)
        return 1

    print(
        f"[PASS] R47-T009 course check: {counts['passed']}/{counts['total']} tests passed, "
        f"hashes_unchanged={run['hashes_unchanged']}, cleaned_up={run['cleaned_up']}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
