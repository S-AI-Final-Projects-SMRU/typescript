#!/usr/bin/env python3
"""Before-and-after behavioral equivalence verification for R47-T004 (linked-list)."""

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

sys.dont_write_bytecode = True

REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_DIR = REPO_ROOT / "exercises" / "practice" / "linked-list"
RESULTS_PATH = Path(__file__).resolve().parent / "results.json"

NAMED_CASES = [
    {
        "name": "add/extract elements to the end of the list with push/pop",
        "ops": [["push", 10], ["push", 20], ["pop"], ["pop"]],
        "expected": [20, 10],
    },
    {
        "name": "extract elements from the beginning of the list with shift",
        "ops": [["push", 10], ["push", 20], ["shift"], ["shift"]],
        "expected": [10, 20],
    },
    {
        "name": "add/extract elements from the beginning of the list with unshift/shift",
        "ops": [["unshift", 10], ["unshift", 20], ["shift"], ["shift"]],
        "expected": [20, 10],
    },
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


def extract_passed_test_names(output: str) -> list[str]:
    ansi_re = re.compile(r"\x1b\[[0-9;]*m")
    clean = ansi_re.sub("", output)
    names: list[str] = []
    for line in clean.splitlines():
        m = re.match(r"^\s*[✓✔]\s+(.+?)(?:\s+\(\d+\s*m?s\))?\s*$", line)
        if m:
            names.append(m.group(1))
    return names


def verify_reference_version(
    label: str,
    reference_source: str,
    solution_rel: Path,
    test_rel: Path,
    test_script: str,
) -> tuple[dict[str, object], list[str]]:
    errors: list[str] = []
    cmd = shlex.split(test_script)
    commands_executed: list[dict[str, object]] = []
    stdout_text = ""
    stderr_text = ""
    test_exit_code: int | None = None
    expected_test_count = 0
    counts: dict[str, int] | None = None
    probe_outputs: list[list[int | None] | None] = [None] * len(NAMED_CASES)

    with tempfile.TemporaryDirectory(prefix=f"r47_t004_{label}_") as tmp_dir:
        tmp_exercise = Path(tmp_dir) / EXERCISE_DIR.name
        shutil.copytree(EXERCISE_DIR, tmp_exercise)

        (tmp_exercise / solution_rel).write_text(reference_source, encoding="utf-8")

        tmp_test = tmp_exercise / test_rel
        test_src = tmp_test.read_text(encoding="utf-8")
        enabled_src = re.sub(r"\bxit\(", "it(", test_src)
        enabled_src = re.sub(r"\bxtest\(", "test(", enabled_src)
        tmp_test.write_text(enabled_src, encoding="utf-8")

        expected_test_count = len(re.findall(r"\b(?:it|test)\(", enabled_src))
        if expected_test_count != 11:
            errors.append(f"[{label}] Expected 11 enabled tests, found {expected_test_count}.")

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
                    f"[{label}] Dependency install failed with code {install_proc.returncode}"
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
                    "const { LinkedList } = await import(modUrl);\n"
                    f"const cases = {cases_json};\n"
                    "const out = cases.map((ops) => {\n"
                    "  const list = new LinkedList();\n"
                    "  const extracted = [];\n"
                    "  for (const op of ops) {\n"
                    "    if (op[0] === 'push') list.push(op[1]);\n"
                    "    else if (op[0] === 'unshift') list.unshift(op[1]);\n"
                    "    else if (op[0] === 'pop') extracted.push(list.pop());\n"
                    "    else if (op[0] === 'shift') extracted.push(list.shift());\n"
                    "  }\n"
                    "  return extracted;\n"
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
                        f"[{label}] Independent probe failed (exit {probe_proc.returncode}): {probe_proc.stderr.strip()}"
                    )
                else:
                    probe_outputs = json.loads(probe_proc.stdout.strip().splitlines()[-1])
        except (FileNotFoundError, PermissionError, json.JSONDecodeError) as exc:
            test_exit_code = 127
            stderr_text = str(exc)
            errors.append(f"[{label}] Failed to execute command: {exc}")

    combined_output = f"{stdout_text}\n{stderr_text}"
    if test_exit_code != 0:
        errors.append(f"[{label}] Test runner exited with non-zero code: {test_exit_code}")

    counts = parse_jest_tests_summary(combined_output)
    if counts is None:
        errors.append(f"[{label}] Could not reliably parse Jest 'Tests:' summary from output.")
    else:
        if counts["total"] == 0:
            errors.append(f"[{label}] Zero tests executed.")
        if counts["total"] != 11:
            errors.append(f"[{label}] Expected 11 total tests, got {counts['total']}.")
        if counts["failed"] != 0:
            errors.append(f"[{label}] Jest reported {counts['failed']} failed test(s).")
        if counts["skipped"] != 0:
            errors.append(f"[{label}] Jest reported {counts['skipped']} skipped test(s).")
        if counts["passed"] != 11:
            errors.append(f"[{label}] Expected 11 passed tests, got {counts['passed']}.")

    passed_test_names = extract_passed_test_names(combined_output)
    named_case_results: list[dict[str, object]] = []
    for idx, case in enumerate(NAMED_CASES):
        case_name = str(case["name"])
        jest_passed = case_name in passed_test_names
        if not jest_passed:
            errors.append(f"[{label}] Jest did not report named case as passing: {case_name}")
        actual_val = probe_outputs[idx] if idx < len(probe_outputs) else None
        probe_matches = actual_val == case["expected"]
        if not probe_matches:
            errors.append(
                f"[{label}] Probe mismatch for {case_name!r}: expected {case['expected']!r}, got {actual_val!r}"
            )
        named_case_results.append(
            {
                "name": case_name,
                "ops": case["ops"],
                "expected": case["expected"],
                "actual": actual_val,
                "jest_passed": jest_passed,
                "probe_matches": probe_matches,
            }
        )

    result = {
        "version": label,
        "reference_sha256": hashlib.sha256(reference_source.encode("utf-8")).hexdigest(),
        "commands_executed": commands_executed,
        "exit_code": test_exit_code,
        "expected_test_count": expected_test_count,
        "counts": counts,
        "passed_test_names": passed_test_names,
        "named_cases": named_case_results,
        "stdout": stdout_text,
        "stderr": stderr_text,
    }
    return result, errors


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

    pkg_json = json.loads((EXERCISE_DIR / "package.json").read_text(encoding="utf-8"))
    test_script = pkg_json["scripts"]["test"]

    git_before_proc = subprocess.run(
        ["git", "show", f"main:exercises/practice/linked-list/{example_rel.as_posix()}"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if git_before_proc.returncode != 0:
        errors.append(
            f"Failed to read baseline reference from main: {git_before_proc.stderr.strip()}"
        )
        before_source = ""
    else:
        before_source = git_before_proc.stdout

    after_source = (EXERCISE_DIR / example_rel).read_text(encoding="utf-8")

    before_result, before_errors = verify_reference_version(
        "before_main", before_source, solution_rel, test_rel, test_script
    )
    after_result, after_errors = verify_reference_version(
        "after_refactored", after_source, solution_rel, test_rel, test_script
    )
    errors.extend(before_errors)
    errors.extend(after_errors)

    jest_counts_match = before_result["counts"] == after_result["counts"]
    test_names_match = before_result["passed_test_names"] == after_result["passed_test_names"]
    probe_outputs_match = [
        c["actual"] for c in before_result["named_cases"]
    ] == [c["actual"] for c in after_result["named_cases"]]
    behavioral_equivalence = (
        not errors and jest_counts_match and test_names_match and probe_outputs_match
    )
    if not (jest_counts_match and test_names_match and probe_outputs_match):
        errors.append("Before and after verification outputs do not match.")

    stub_hash_after = sha256_file(orig_stub_path)
    stub_text_after = orig_stub_path.read_text(encoding="utf-8")
    if stub_hash_before != stub_hash_after or "Remove this line and implement the function" not in stub_text_after:
        errors.append("Original learner stub linked-list.ts was modified or solved.")

    tool_versions = {
        "python": sys.version.split()[0],
        "node": get_tool_version(["node", "--version"]),
        "corepack": get_tool_version(["corepack", "--version"]),
        "yarn": get_tool_version(["corepack", "yarn", "--version"]),
    }

    results = {
        "task": "R47-T004",
        "exercise": "linked-list",
        "verification_status": "passed" if not errors else "failed",
        "behavioral_equivalence": {
            "equivalent": behavioral_equivalence,
            "jest_counts_match": jest_counts_match,
            "passed_test_names_match": test_names_match,
            "probe_outputs_match": probe_outputs_match,
        },
        "before_verification": before_result,
        "after_verification": after_result,
        "learner_stub": {
            "path": str(orig_stub_path.relative_to(REPO_ROOT)),
            "sha256_before": stub_hash_before,
            "sha256_after": stub_hash_after,
            "unchanged": stub_hash_before == stub_hash_after,
        },
        "tool_versions": tool_versions,
        "errors": errors,
    }

    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_PATH.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")

    if errors:
        for err in errors:
            print(f"[FAIL] {err}", file=sys.stderr)
        return 1

    print(
        f"[PASS] Before: {before_result['counts']['passed']}/{before_result['counts']['total']} passed; "
        f"After: {after_result['counts']['passed']}/{after_result['counts']['total']} passed; "
        f"behavioral_equivalence={behavioral_equivalence}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
