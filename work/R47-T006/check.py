#!/usr/bin/env python3
"""Verification script for R47-T006 (run-length-encoding)."""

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
EXERCISE_DIR = REPO_ROOT / "exercises" / "practice" / "run-length-encoding"
ALTERNATIVE_PATH = Path(__file__).resolve().parent / "alternative.ts"
RESULTS_PATH = Path(__file__).resolve().parent / "results.json"

PROBE_CASES = [
    {"name": "empty string (encode)", "fn": "encode", "input": "", "expected": ""},
    {"name": "empty string (decode)", "fn": "decode", "input": "", "expected": ""},
    {
        "name": "single characters only are encoded without count",
        "fn": "encode",
        "input": "XYZ",
        "expected": "XYZ",
    },
    {
        "name": "string with no single characters",
        "fn": "encode",
        "input": "AABBBCCCC",
        "expected": "2A3B4C",
    },
    {
        "name": "multiple whitespace mixed in string (encode)",
        "fn": "encode",
        "input": "  hsqq qww  ",
        "expected": "2 hs2q q2w2 ",
    },
    {
        "name": "multiple whitespace mixed in string (decode)",
        "fn": "decode",
        "input": "2 hs2q q2w2 ",
        "expected": "  hsqq qww  ",
    },
    {
        "name": "multi-digit counts (encode)",
        "fn": "encode",
        "input": "WWWWWWWWWWWWBWWWWWWWWWWWWBBBWWWWWWWWWWWWWWWWWWWWWWWWB",
        "expected": "12WB12W3B24WB",
    },
    {
        "name": "multi-digit counts (decode)",
        "fn": "decode",
        "input": "12WB12W3B24WB",
        "expected": "WWWWWWWWWWWWBWWWWWWWWWWWWBBBWWWWWWWWWWWWWWWWWWWWWWWWB",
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


def verify_implementation(
    label: str,
    impl_source: str,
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
    probe_outputs: list[str | None] = [None] * len(PROBE_CASES)

    with tempfile.TemporaryDirectory(prefix=f"r47_t006_{label}_") as tmp_dir:
        tmp_exercise = Path(tmp_dir) / EXERCISE_DIR.name
        shutil.copytree(EXERCISE_DIR, tmp_exercise)

        (tmp_exercise / solution_rel).write_text(impl_source, encoding="utf-8")

        tmp_test = tmp_exercise / test_rel
        test_src = tmp_test.read_text(encoding="utf-8")
        enabled_src = re.sub(r"\bxdescribe\(", "describe(", test_src)
        enabled_src = re.sub(r"\bxit\(", "it(", enabled_src)
        enabled_src = re.sub(r"\bxtest\(", "test(", enabled_src)
        tmp_test.write_text(enabled_src, encoding="utf-8")

        expected_test_count = len(re.findall(r"\b(?:it|test)\(", enabled_src))
        if expected_test_count != 13:
            errors.append(f"[{label}] Expected 13 enabled tests, found {expected_test_count}.")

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

                cases_json = json.dumps(
                    [{"fn": c["fn"], "input": c["input"]} for c in PROBE_CASES]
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
                    "const { encode, decode } = await import(modUrl);\n"
                    f"const cases = {cases_json};\n"
                    "const out = cases.map((c) => (c.fn === 'encode' ? encode(c.input) : decode(c.input)));\n"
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
        if counts["total"] != 13:
            errors.append(f"[{label}] Expected 13 total tests, got {counts['total']}.")
        if counts["failed"] != 0:
            errors.append(f"[{label}] Jest reported {counts['failed']} failed test(s).")
        if counts["skipped"] != 0:
            errors.append(f"[{label}] Jest reported {counts['skipped']} skipped test(s).")
        if counts["passed"] != 13:
            errors.append(f"[{label}] Expected 13 passed tests, got {counts['passed']}.")

    passed_test_names = extract_passed_test_names(combined_output)
    probe_results: list[dict[str, object]] = []
    for idx, case in enumerate(PROBE_CASES):
        actual_val = probe_outputs[idx] if idx < len(probe_outputs) else None
        probe_matches = actual_val == case["expected"]
        if not probe_matches:
            errors.append(
                f"[{label}] Probe mismatch for {case['name']!r}: expected {case['expected']!r}, got {actual_val!r}"
            )
        probe_results.append(
            {
                "name": case["name"],
                "fn": case["fn"],
                "input": case["input"],
                "expected": case["expected"],
                "actual": actual_val,
                "probe_matches": probe_matches,
            }
        )

    result = {
        "approach": label,
        "implementation_sha256": hashlib.sha256(impl_source.encode("utf-8")).hexdigest(),
        "commands_executed": commands_executed,
        "exit_code": test_exit_code,
        "expected_test_count": expected_test_count,
        "counts": counts,
        "passed_test_names": passed_test_names,
        "probe_cases": probe_results,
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

    ref_source = (EXERCISE_DIR / example_rel).read_text(encoding="utf-8")
    alt_source = ALTERNATIVE_PATH.read_text(encoding="utf-8")

    ref_result, ref_errors = verify_implementation(
        "regex_reference", ref_source, solution_rel, test_rel, test_script
    )
    alt_result, alt_errors = verify_implementation(
        "iterative_alternative", alt_source, solution_rel, test_rel, test_script
    )
    errors.extend(ref_errors)
    errors.extend(alt_errors)

    jest_counts_match = ref_result["counts"] == alt_result["counts"]
    test_names_match = ref_result["passed_test_names"] == alt_result["passed_test_names"]
    probe_outputs_match = [
        c["actual"] for c in ref_result["probe_cases"]
    ] == [c["actual"] for c in alt_result["probe_cases"]]
    behavioral_equivalence = (
        not errors and jest_counts_match and test_names_match and probe_outputs_match
    )
    if not (jest_counts_match and test_names_match and probe_outputs_match):
        errors.append("Reference and alternative verification outputs do not match.")

    stub_hash_after = sha256_file(orig_stub_path)
    stub_text_after = orig_stub_path.read_text(encoding="utf-8")
    if stub_hash_before != stub_hash_after or "Remove this line and implement the function" not in stub_text_after:
        errors.append("Original learner stub run-length-encoding.ts was modified or solved.")

    tool_versions = {
        "python": sys.version.split()[0],
        "node": get_tool_version(["node", "--version"]),
        "corepack": get_tool_version(["corepack", "--version"]),
        "yarn": get_tool_version(["corepack", "yarn", "--version"]),
    }

    results = {
        "task": "R47-T006",
        "exercise": "run-length-encoding",
        "verification_status": "passed" if not errors else "failed",
        "behavioral_equivalence": {
            "equivalent": behavioral_equivalence,
            "jest_counts_match": jest_counts_match,
            "passed_test_names_match": test_names_match,
            "probe_outputs_match": probe_outputs_match,
        },
        "reference_verification": ref_result,
        "alternative_verification": alt_result,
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
        f"[PASS] Reference: {ref_result['counts']['passed']}/{ref_result['counts']['total']} passed; "
        f"Alternative: {alt_result['counts']['passed']}/{alt_result['counts']['total']} passed; "
        f"behavioral_equivalence={behavioral_equivalence}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
