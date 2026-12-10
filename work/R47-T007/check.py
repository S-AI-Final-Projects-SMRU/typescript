#!/usr/bin/env python3
"""Verification script for R47-T007 (space-age)."""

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
EXERCISE_DIR = REPO_ROOT / "exercises" / "practice" / "space-age"
HINTS_PATH = EXERCISE_DIR / ".docs" / "hints.md"
RESULTS_PATH = Path(__file__).resolve().parent / "results.json"

NAMED_CASES = [
    {
        "uuid": "84f609af-5a91-4d68-90a3-9e32d8a5cd34",
        "name": "age on Earth",
        "planet": "earth",
        "seconds": 1000000000,
        "expected": 31.69,
    },
    {
        "uuid": "ca20c4e9-6054-458c-9312-79679ffab40b",
        "name": "age on Mercury",
        "planet": "mercury",
        "seconds": 2134835688,
        "expected": 280.88,
    },
    {
        "uuid": "502c6529-fd1b-41d3-8fab-65e03082b024",
        "name": "age on Venus",
        "planet": "venus",
        "seconds": 189839836,
        "expected": 9.78,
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


def extract_ts_blocks(markdown_text: str) -> list[str]:
    return [
        m.group(1).strip()
        for m in re.finditer(r"```ts\n(.*?)\n```", markdown_text, flags=re.DOTALL)
    ]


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
    toml_data = tomllib.loads(tests_toml_path.read_text(encoding="utf-8"))
    included_uuids = [
        uid for uid, entry in toml_data.items() if isinstance(entry, dict) and entry.get("include", True)
    ]
    excluded_uuids = [
        uid for uid, entry in toml_data.items() if isinstance(entry, dict) and not entry.get("include", True)
    ]

    hints_text = HINTS_PATH.read_text(encoding="utf-8")
    ts_blocks = extract_ts_blocks(hints_text)
    if len(ts_blocks) < 3:
        errors.append(f"Expected at least 3 fenced ```ts blocks in hints.md, found {len(ts_blocks)}.")
        valid_block, invalid_uncast_block, pitfall_cast_block = "", "", ""
    else:
        valid_block, invalid_uncast_block, pitfall_cast_block = ts_blocks[0], ts_blocks[1], ts_blocks[2]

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
    probe_outputs: list[float | None] = [None] * len(NAMED_CASES)
    micro_example_results: dict[str, object] = {}

    with tempfile.TemporaryDirectory(prefix="r47_t007_") as tmp_dir:
        tmp_exercise = Path(tmp_dir) / "space-age"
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
        if expected_test_count != len(included_uuids):
            errors.append(
                f"Expected {len(included_uuids)} enabled tests matching tests.toml, found {expected_test_count}."
            )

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
                    [{"planet": c["planet"], "seconds": c["seconds"]} for c in NAMED_CASES]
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
                    "const { age } = await import(modUrl);\n"
                    f"const cases = {cases_json};\n"
                    "console.log(JSON.stringify(cases.map((c) => age(c.planet, c.seconds))));\n"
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
                        "command": "corepack yarn node --input-type=module -e <age reference probe>",
                        "exit_code": probe_proc.returncode,
                    }
                )
                if probe_proc.returncode != 0:
                    errors.append(
                        f"Reference probe failed (exit {probe_proc.returncode}): {probe_proc.stderr.strip()}"
                    )
                else:
                    probe_outputs = json.loads(probe_proc.stdout.strip().splitlines()[-1])

                if valid_block and invalid_uncast_block and pitfall_cast_block:
                    valid_file = Path(tmp_dir) / "micro_valid.ts"
                    uncast_file = Path(tmp_dir) / "micro_uncast.ts"
                    pitfall_file = Path(tmp_dir) / "micro_pitfall.ts"

                    valid_file.write_text(
                        valid_block + "\nexport { validResult };\n", encoding="utf-8"
                    )
                    uncast_file.write_text(
                        valid_block + "\n" + invalid_uncast_block + "\n", encoding="utf-8"
                    )
                    pitfall_file.write_text(
                        valid_block + "\n" + pitfall_cast_block + "\nexport { validResult, pitfallResult };\n",
                        encoding="utf-8",
                    )

                    micro_js = (
                        "import fs from 'node:fs';\n"
                        "import { createRequire } from 'node:module';\n"
                        "const require = createRequire(import.meta.url);\n"
                        "const ts = require('typescript');\n"
                        "function checkFile(filePath) {\n"
                        "  const opts = { strict: true, target: ts.ScriptTarget.ES2020, module: ts.ModuleKind.Node16, moduleResolution: ts.ModuleResolutionKind.Node16, skipLibCheck: true, noEmit: true };\n"
                        "  const program = ts.createProgram([filePath], opts);\n"
                        "  const diags = ts.getPreEmitDiagnostics(program);\n"
                        "  return diags.map((d) => ({ code: d.code, message: ts.flattenDiagnosticMessageText(d.messageText, ' ') }));\n"
                        "}\n"
                        f"const validDiags = checkFile({json.dumps(str(valid_file))});\n"
                        f"const uncastDiags = checkFile({json.dumps(str(uncast_file))});\n"
                        f"const pitfallDiags = checkFile({json.dumps(str(pitfall_file))});\n"
                        f"const pitfallSrc = fs.readFileSync({json.dumps(str(pitfall_file))}, 'utf8');\n"
                        "const jsOut = ts.transpileModule(pitfallSrc, { compilerOptions: { module: ts.ModuleKind.ES2020, target: ts.ScriptTarget.ES2020 } }).outputText;\n"
                        "const mod = await import('data:text/javascript;base64,' + Buffer.from(jsOut, 'utf8').toString('base64'));\n"
                        "console.log(JSON.stringify({\n"
                        "  validDiags,\n"
                        "  uncastDiags,\n"
                        "  pitfallDiags,\n"
                        "  validResult: mod.validResult,\n"
                        "  pitfallIsNaN: Number.isNaN(mod.pitfallResult),\n"
                        "  pitfallString: String(mod.pitfallResult),\n"
                        "}));\n"
                    )
                    micro_proc = subprocess.run(
                        ["corepack", "yarn", "node", "--input-type=module", "-e", micro_js],
                        cwd=tmp_exercise,
                        env=env,
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    commands_executed.append(
                        {
                            "command": "corepack yarn node --input-type=module -e <ts.createProgram micro-example check>",
                            "exit_code": micro_proc.returncode,
                        }
                    )
                    if micro_proc.returncode != 0:
                        errors.append(
                            f"Micro-example check failed (exit {micro_proc.returncode}): {micro_proc.stderr.strip()}"
                        )
                    else:
                        micro_data = json.loads(micro_proc.stdout.strip().splitlines()[-1])
                        if micro_data["validDiags"]:
                            errors.append(f"Valid micro-example had TypeScript diagnostics: {micro_data['validDiags']}")
                        if not micro_data["uncastDiags"]:
                            errors.append("Uncast invalid micro-example unexpectedly passed TypeScript type-checking.")
                        if micro_data["pitfallDiags"]:
                            errors.append(f"Type-asserted pitfall micro-example had TypeScript diagnostics: {micro_data['pitfallDiags']}")
                        if micro_data["validResult"] != 20:
                            errors.append(f"Valid micro-example expected 20, got {micro_data['validResult']!r}")
                        if not micro_data["pitfallIsNaN"]:
                            errors.append(f"Pitfall micro-example expected NaN, got {micro_data['pitfallString']!r}")
                        micro_example_results = {
                            "extracted_from": str(HINTS_PATH.relative_to(REPO_ROOT)),
                            "valid_example": {
                                "expected": 20,
                                "actual": micro_data["validResult"],
                                "diagnostics_count": len(micro_data["validDiags"]),
                                "passed": len(micro_data["validDiags"]) == 0 and micro_data["validResult"] == 20,
                            },
                            "uncast_invalid_example": {
                                "expected": "compile-time TypeScript diagnostic",
                                "diagnostics": micro_data["uncastDiags"],
                                "rejected_at_compile_time": len(micro_data["uncastDiags"]) > 0,
                            },
                            "type_asserted_pitfall_example": {
                                "expected": "NaN",
                                "actual": micro_data["pitfallString"],
                                "diagnostics_count": len(micro_data["pitfallDiags"]),
                                "passed": len(micro_data["pitfallDiags"]) == 0 and micro_data["pitfallIsNaN"] is True,
                            },
                        }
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
                "inputs": {"planet": case["planet"], "seconds": case["seconds"]},
                "expected": case["expected"],
                "actual": actual_val,
                "jest_passed": jest_passed,
                "probe_matches": probe_matches,
            }
        )

    stub_hash_after = sha256_file(orig_stub_path)
    stub_text_after = orig_stub_path.read_text(encoding="utf-8")
    if stub_hash_before != stub_hash_after or "Remove this line and implement the function" not in stub_text_after:
        errors.append("Original learner stub space-age.ts was modified or solved.")

    results = {
        "task": "R47-T007",
        "exercise": "space-age",
        "verification_status": "passed" if not errors else "failed",
        "toml_counts": {
            "included": len(included_uuids),
            "excluded": len(excluded_uuids),
        },
        "commands_executed": commands_executed,
        "exit_code": test_exit_code,
        "expected_test_count": expected_test_count,
        "counts": counts,
        "named_cases": named_case_results,
        "micro_examples": micro_example_results,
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
