#!/usr/bin/env python3
"""Verification script for R47-T003 (list-ops)."""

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
EXERCISE_DIR = REPO_ROOT / "exercises" / "practice" / "list-ops"
RESULTS_PATH = Path(__file__).resolve().parent / "results.json"

PROBE_CASES = [
    {"name": "empty lists", "left": [], "right": [], "expected": []},
    {"name": "list to empty list", "left": [], "right": [1, 2, 3, 4], "expected": [1, 2, 3, 4]},
    {"name": "empty list to list", "left": [1, 2, 3, 4], "right": [], "expected": [1, 2, 3, 4]},
    {"name": "minimal diagnostic (Cons.append(Null))", "left": [1], "right": [], "expected": [1]},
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


def extract_failed_test_names(output: str) -> list[str]:
    ansi_re = re.compile(r"\x1b\[[0-9;]*m")
    clean = ansi_re.sub("", output)
    names: list[str] = []
    for line in clean.splitlines():
        m = re.match(r"^\s*[✕×]\s+(.+?)(?:\s+\(\d+\s*m?s\))?\s*$", line)
        if m:
            names.append(m.group(1))
    return names


def create_cons_append_mutant(ref_source: str) -> str:
    pattern = re.compile(
        r"(public append\(other: Cons<T>\): Cons<T> \{\n\s*return )other\.foldl\(\(result, item\) => result\.push\(item\), this\)(\n\s*\})"
    )
    mutated, count = pattern.subn(r"\1other\2", ref_source, count=1)
    if count != 1:
        raise RuntimeError("Could not locate Cons.append implementation to mutate.")
    return mutated


def run_in_temp_copy(
    label: str,
    ref_source: str,
    solution_rel: Path,
    test_rel: Path,
    test_script: str,
) -> dict[str, object]:
    cmd = shlex.split(test_script)
    commands_executed: list[dict[str, object]] = []
    stdout_text = ""
    stderr_text = ""
    test_exit_code: int | None = None
    expected_test_count = 0
    probe_outputs: list[list[int] | None] = [None] * len(PROBE_CASES)

    with tempfile.TemporaryDirectory(prefix=f"r47_t003_{label}_") as tmp_dir:
        tmp_exercise = Path(tmp_dir) / EXERCISE_DIR.name
        shutil.copytree(EXERCISE_DIR, tmp_exercise)

        (tmp_exercise / solution_rel).write_text(ref_source, encoding="utf-8")

        tmp_test = tmp_exercise / test_rel
        test_src = tmp_test.read_text(encoding="utf-8")
        enabled_src = re.sub(r"\bxit\(", "it(", test_src)
        enabled_src = re.sub(r"\bxtest\(", "test(", enabled_src)
        tmp_test.write_text(enabled_src, encoding="utf-8")

        expected_test_count = len(re.findall(r"\b(?:it|test)\(", enabled_src))

        env = os.environ.copy()
        env["CI"] = "true"
        env["JEST_WATCH"] = "false"

        install_cmd = ["corepack", "yarn", "install", "--no-immutable"]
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
                [{"left": c["left"], "right": c["right"]} for c in PROBE_CASES]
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
                "const { List } = await import(modUrl);\n"
                f"const cases = {cases_json};\n"
                "const out = cases.map((c) => {\n"
                "  const res = List.create(...c.left).append(List.create(...c.right));\n"
                "  const vals = [];\n"
                "  res.forEach((v) => vals.push(v));\n"
                "  return vals;\n"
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
                    "command": "corepack yarn node --input-type=module -e <ts.transpileModule + Node ESM probe>",
                    "exit_code": probe_proc.returncode,
                }
            )
            if probe_proc.returncode == 0:
                probe_outputs = json.loads(probe_proc.stdout.strip().splitlines()[-1])

    combined_output = f"{stdout_text}\n{stderr_text}"
    counts = parse_jest_tests_summary(combined_output)
    failed_names = extract_failed_test_names(combined_output)

    probe_results: list[dict[str, object]] = []
    for idx, case in enumerate(PROBE_CASES):
        actual_val = probe_outputs[idx] if idx < len(probe_outputs) else None
        probe_results.append(
            {
                "name": case["name"],
                "left": case["left"],
                "right": case["right"],
                "expected": case["expected"],
                "actual": actual_val,
                "matches_expected": actual_val == case["expected"],
            }
        )

    return {
        "label": label,
        "reference_sha256": hashlib.sha256(ref_source.encode("utf-8")).hexdigest(),
        "commands_executed": commands_executed,
        "exit_code": test_exit_code,
        "expected_test_count": expected_test_count,
        "counts": counts,
        "failed_test_names": failed_names,
        "probe_cases": probe_results,
        "stdout": stdout_text,
        "stderr": stderr_text,
    }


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

    orig_source = (EXERCISE_DIR / example_rel).read_text(encoding="utf-8")
    mutant_source = create_cons_append_mutant(orig_source)

    orig_run = run_in_temp_copy("original_reference", orig_source, solution_rel, test_rel, test_script)
    mutant_run = run_in_temp_copy("cons_append_mutant", mutant_source, solution_rel, test_rel, test_script)

    if orig_run["exit_code"] != 0:
        errors.append(f"Original reference failed with exit code {orig_run['exit_code']}")
    orig_counts = orig_run["counts"]
    if not isinstance(orig_counts, dict):
        errors.append("Could not parse Jest summary for original reference.")
    else:
        if orig_counts["total"] == 0 or orig_counts["total"] != 21:
            errors.append(f"Expected 21 total tests for original, got {orig_counts['total']}.")
        if orig_counts["failed"] != 0 or orig_counts["skipped"] != 0 or orig_counts["passed"] != 21:
            errors.append(f"Original reference did not pass 21/21 tests: {orig_counts}")

    for probe in orig_run["probe_cases"]:
        if not probe["matches_expected"]:
            errors.append(
                f"Original probe mismatch for {probe['name']!r}: expected {probe['expected']!r}, got {probe['actual']!r}"
            )

    if mutant_run["exit_code"] == 0:
        errors.append("Cons.append mutant unexpectedly exited 0.")
    if "empty list to list" not in mutant_run["failed_test_names"]:
        errors.append(
            f"Expected 'empty list to list' to reject Cons.append mutant, failed tests were: {mutant_run['failed_test_names']}"
        )

    minimal_probe = next(
        p for p in mutant_run["probe_cases"] if p["name"] == "minimal diagnostic (Cons.append(Null))"
    )
    if minimal_probe["actual"] != []:
        errors.append(
            f"Expected mutant minimal diagnostic output [], got {minimal_probe['actual']!r}"
        )

    stub_hash_after = sha256_file(orig_stub_path)
    stub_text_after = orig_stub_path.read_text(encoding="utf-8")
    if stub_hash_before != stub_hash_after or "Remove this line and implement the function" not in stub_text_after:
        errors.append("Original learner stub list-ops.ts was modified or solved.")

    tool_versions = {
        "python": sys.version.split()[0],
        "node": get_tool_version(["node", "--version"]),
        "corepack": get_tool_version(["corepack", "--version"]),
        "yarn": get_tool_version(["corepack", "yarn", "--version"]),
    }

    results = {
        "task": "R47-T003",
        "exercise": "list-ops",
        "verification_status": "passed" if not errors else "failed",
        "mutation_summary": {
            "target": "Cons.append",
            "mutation": "return other (instead of other.foldl((result, item) => result.push(item), this))",
            "rejected_by_named_case": "empty list to list",
            "minimal_diagnostic_input": "List.create(1).append(List.create())",
        },
        "original_verification": orig_run,
        "mutant_verification": mutant_run,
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
        f"[PASS] Original: {orig_counts['passed']}/{orig_counts['total']} passed (exit 0); "
        f"Mutant rejected by 'empty list to list' (exit {mutant_run['exit_code']})."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
