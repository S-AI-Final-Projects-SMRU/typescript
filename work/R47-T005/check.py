#!/usr/bin/env python3
"""Verification and batched cost-measurement script for R47-T005 (rna-transcription)."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import shutil
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True

REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_DIR = REPO_ROOT / "exercises" / "practice" / "rna-transcription"
RESULTS_PATH = Path(__file__).resolve().parent / "results.json"

NAMED_CASES = [
    {"name": "transcribes cytosine to guanine", "input": "C", "expected": "G"},
    {"name": "transcribes guanine to cytosine", "input": "G", "expected": "C"},
    {"name": "transcribes adenine to uracil", "input": "A", "expected": "U"},
]

BENCHMARK_SIZES = [
    {"size_nucleotides": 1, "input": "C", "expected": "G"},
    {"size_nucleotides": 12, "input": "ACGTGGTCTTAA", "expected": "UGCACCAGAAUU"},
    {
        "size_nucleotides": 120,
        "input": "ACGTGGTCTTAA" * 10,
        "expected": "UGCACCAGAAUU" * 10,
    },
]

CALLS_PER_SAMPLE = 5000
REPETITIONS = 7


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
    bench_data: dict[str, object] = {}

    with tempfile.TemporaryDirectory(prefix="r47_t005_") as tmp_dir:
        tmp_exercise = Path(tmp_dir) / EXERCISE_DIR.name
        shutil.copytree(EXERCISE_DIR, tmp_exercise)

        shutil.copyfile(tmp_exercise / example_rel, tmp_exercise / solution_rel)
        tmp_test = tmp_exercise / test_rel
        test_src = tmp_test.read_text(encoding="utf-8")
        enabled_src = re.sub(r"\bxit\(", "it(", test_src)
        enabled_src = re.sub(r"\bxtest\(", "test(", enabled_src)
        tmp_test.write_text(enabled_src, encoding="utf-8")

        expected_test_count = len(re.findall(r"\b(?:it|test)\(", enabled_src))
        if expected_test_count != 8:
            errors.append(f"Expected 8 enabled tests, found {expected_test_count}.")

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

                named_json = json.dumps(NAMED_CASES)
                bench_json = json.dumps(BENCHMARK_SIZES)
                probe_js = (
                    "import fs from 'node:fs';\n"
                    "import { createRequire } from 'node:module';\n"
                    "import { performance } from 'node:perf_hooks';\n"
                    "const require = createRequire(import.meta.url);\n"
                    "const ts = require('typescript');\n"
                    "const t0 = performance.now();\n"
                    f"const src = fs.readFileSync('{solution_rel.as_posix()}', 'utf8');\n"
                    "const transpiled = ts.transpileModule(src, {\n"
                    "  compilerOptions: { module: ts.ModuleKind.ES2020, target: ts.ScriptTarget.ES2020 }\n"
                    "}).outputText;\n"
                    "const t1 = performance.now();\n"
                    "const modUrl = 'data:text/javascript;base64,' + Buffer.from(transpiled, 'utf8').toString('base64');\n"
                    "const { toRna } = await import(modUrl);\n"
                    "const t2 = performance.now();\n"
                    f"const namedCases = {named_json};\n"
                    "const namedResults = namedCases.map((c) => {\n"
                    "  const actual = toRna(c.input);\n"
                    "  return { name: c.name, input: c.input, expected: c.expected, actual, matches: actual === c.expected };\n"
                    "});\n"
                    "if (namedResults.some((r) => !r.matches)) {\n"
                    "  throw new Error('Named case correctness check failed before timing.');\n"
                    "}\n"
                    f"const benchSizes = {bench_json};\n"
                    f"const callsPerSample = {CALLS_PER_SAMPLE};\n"
                    f"const repetitions = {REPETITIONS};\n"
                    "const sizeResults = [];\n"
                    "for (const spec of benchSizes) {\n"
                    "  const preCheck = toRna(spec.input);\n"
                    "  if (preCheck !== spec.expected) {\n"
                    "    throw new Error(`Correctness assertion failed before timing for N=${spec.size_nucleotides}`);\n"
                    "  }\n"
                    "  const samplesPerCallMs = [];\n"
                    "  let verifiedAllBatches = true;\n"
                    "  for (let rep = 0; rep < repetitions; rep++) {\n"
                    "    let checksumLen = 0;\n"
                    "    const start = performance.now();\n"
                    "    for (let i = 0; i < callsPerSample; i++) {\n"
                    "      const out = toRna(spec.input);\n"
                    "      checksumLen += out.length;\n"
                    "    }\n"
                    "    const elapsedMs = performance.now() - start;\n"
                    "    if (checksumLen !== callsPerSample * spec.expected.length) {\n"
                    "      verifiedAllBatches = false;\n"
                    "    }\n"
                    "    samplesPerCallMs.push(elapsedMs / callsPerSample);\n"
                    "  }\n"
                    "  sizeResults.push({\n"
                    "    size_nucleotides: spec.size_nucleotides,\n"
                    "    input_length: spec.input.length,\n"
                    "    output_length: preCheck.length,\n"
                    "    calls_per_sample: callsPerSample,\n"
                    "    repetitions,\n"
                    "    verified_all_batches: verifiedAllBatches,\n"
                    "    samples_per_call_ms: samplesPerCallMs,\n"
                    "  });\n"
                    "}\n"
                    "console.log(JSON.stringify({\n"
                    "  startup_and_compile_ms: { transpile_ms: t1 - t0, import_ms: t2 - t1 },\n"
                    "  named_results: namedResults,\n"
                    "  size_results: sizeResults,\n"
                    "}));\n"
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
                        "command": "corepack yarn node --input-type=module -e <ts.transpileModule correctness + batched timing>",
                        "exit_code": probe_proc.returncode,
                    }
                )
                if probe_proc.returncode != 0:
                    errors.append(
                        f"Benchmark/probe process failed (exit {probe_proc.returncode}): {probe_proc.stderr.strip()}"
                    )
                else:
                    bench_data = json.loads(probe_proc.stdout.strip().splitlines()[-1])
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
        if counts["total"] != 8:
            errors.append(f"Expected 8 total tests, but Jest reported {counts['total']}.")
        if counts["failed"] != 0:
            errors.append(f"Jest reported {counts['failed']} failed test(s).")
        if counts["skipped"] != 0:
            errors.append(f"Jest reported {counts['skipped']} skipped test(s).")
        if counts["passed"] != 8:
            errors.append(f"Expected 8 passed tests, but Jest reported {counts['passed']}.")

    passed_names = extract_passed_test_names(combined_output)
    for case in NAMED_CASES:
        if case["name"] not in passed_names:
            errors.append(f"Jest did not report named case as passing: {case['name']}")

    size_measurements: list[dict[str, object]] = []
    for item in bench_data.get("size_results", []):
        samples = item["samples_per_call_ms"]
        med_ms = statistics.median(samples)
        if not item.get("verified_all_batches", False):
            errors.append(
                f"Batch output checksum verification failed for N={item['size_nucleotides']}"
            )
        size_measurements.append(
            {
                "size_nucleotides": item["size_nucleotides"],
                "input_length": item["input_length"],
                "output_length": item["output_length"],
                "calls_per_sample": item["calls_per_sample"],
                "repetitions": item["repetitions"],
                "verified_all_batches": item["verified_all_batches"],
                "samples_per_call_ms": [round(s, 8) for s in samples],
                "median_per_call_ms": round(med_ms, 8),
                "median_per_call_ns": round(med_ms * 1_000_000.0, 2),
            }
        )

    if len(size_measurements) != 3:
        errors.append(f"Expected 3 benchmark size measurements, got {len(size_measurements)}.")

    stub_hash_after = sha256_file(orig_stub_path)
    stub_text_after = orig_stub_path.read_text(encoding="utf-8")
    if stub_hash_before != stub_hash_after or "Remove this line and implement the function" not in stub_text_after:
        errors.append("Original learner stub rna-transcription.ts was modified or solved.")

    results = {
        "task": "R47-T005",
        "exercise": "rna-transcription",
        "verification_status": "passed" if not errors else "failed",
        "measurement_note": "Environment-specific batched Node/V8 per-call measurements (not proof of theoretical complexity); process startup and TypeScript compilation are separated from algorithm execution, and no speedup is claimed.",
        "commands_executed": commands_executed,
        "exit_code": test_exit_code,
        "expected_test_count": expected_test_count,
        "counts": counts,
        "named_cases": bench_data.get("named_results", []),
        "startup_and_compile_ms": bench_data.get("startup_and_compile_ms", {}),
        "size_measurements": size_measurements,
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
