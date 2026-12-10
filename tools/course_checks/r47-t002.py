#!/usr/bin/env python3
"""Reusable course check for R47-T002 (rotational-cipher)."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_REL = Path("exercises") / "practice" / "rotational-cipher"
EXERCISE_DIR = REPO_ROOT / EXERCISE_REL

SYNCED_DIRECT_FILES = [
    Path(".vscode/extensions.json"),
    Path(".vscode/settings.json"),
    Path(".yarnrc.yml"),
    Path("babel.config.cjs"),
    Path("eslint.config.mjs"),
    Path("jest.config.cjs"),
    Path("test-runner.mjs"),
    Path("tsconfig.json"),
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


def extract_jest_case_names(test_src: str) -> list[str]:
    return [
        m.group(2)
        for m in re.finditer(r"\b(?:it|x?it|test|x?test)\(\s*(['\"])(.+?)\1\s*,", test_src)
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


def validate_toml_and_tests(
    exercise_dir: Path = EXERCISE_DIR,
) -> tuple[dict[str, object], list[str]]:
    errors: list[str] = []

    config_path = exercise_dir / ".meta" / "config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    files_cfg = config["files"]
    test_rel = Path(files_cfg["test"][0])

    tests_toml_path = exercise_dir / ".meta" / "tests.toml"
    toml_valid = False
    uuid_mappings: list[dict[str, object]] = []
    toml_descriptions: list[str] = []

    try:
        toml_data = tomllib.loads(tests_toml_path.read_text(encoding="utf-8"))
        toml_valid = True
    except tomllib.TOMLDecodeError as exc:
        errors.append(f"Failed to parse {tests_toml_path}: {exc}")
        toml_data = {}

    if toml_valid:
        for uid, entry in toml_data.items():
            if not isinstance(entry, dict):
                continue
            desc = entry.get("description")
            included = bool(entry.get("include", True))
            if not isinstance(desc, str) or not desc.strip():
                errors.append(f"Missing description for UUID {uid} in tests.toml")
            else:
                toml_descriptions.append(desc)
            uuid_mappings.append(
                {
                    "uuid": uid,
                    "description": desc,
                    "included": included,
                }
            )
        if len(uuid_mappings) != 10:
            errors.append(
                f"Expected 10 canonical UUIDs in tests.toml, found {len(uuid_mappings)}."
            )

    test_src = (exercise_dir / test_rel).read_text(encoding="utf-8")
    test_names = extract_jest_case_names(test_src)
    missing_in_tests = [d for d in toml_descriptions if d not in test_names]
    extra_in_tests = [c for c in test_names if c not in toml_descriptions]

    if missing_in_tests:
        errors.append(
            f"Canonical cases missing from {test_rel.as_posix()}: {missing_in_tests}"
        )
    if extra_in_tests:
        errors.append(
            f"Unexpected test cases not in tests.toml: {extra_in_tests}"
        )
    if len(test_names) != 10:
        errors.append(f"Expected 10 test cases in {test_rel.as_posix()}, found {len(test_names)}.")

    tstyche_flag = bool(config.get("custom", {}).get("flag.tests.tstyche", False))
    tstyche_status = {
        "enabled": tstyche_flag,
        "config_flag": tstyche_flag,
        "banner_symbol": "✅" if tstyche_flag else "❌",
        "meaning": (
            "Enabled in .meta/config.json"
            if tstyche_flag
            else "Intentionally disabled in .meta/config.json (flag.tests.tstyche = false); test-runner.mjs skips corepack yarn test:types, so 'tstyche: ❌' is a capability indicator, not a test failure."
        ),
    }

    summary = {
        "toml_valid": toml_valid,
        "total_uuids": len(uuid_mappings),
        "uuid_mappings": uuid_mappings,
        "test_case_count": len(test_names),
        "missing_canonical_cases": missing_in_tests,
        "extra_test_cases": extra_in_tests,
        "tstyche_status": tstyche_status,
    }
    return summary, errors


def _run_sync_in_temp_workspace(
    workspace_dir: Path,
    test_rel: Path,
) -> tuple[dict[str, str], str, str, list[dict[str, object]], list[str]]:
    errors: list[str] = []
    cmds: list[dict[str, object]] = []

    for fname in ("package.json", "yarn.lock", ".yarnrc.yml"):
        shutil.copyfile(REPO_ROOT / fname, workspace_dir / fname)
    for dname in (".yarn", "common", "scripts"):
        shutil.copytree(REPO_ROOT / dname, workspace_dir / dname)
    shutil.copytree(EXERCISE_DIR, workspace_dir / EXERCISE_REL)

    test_file = workspace_dir / EXERCISE_REL / test_rel
    test_hash_before = sha256_file(test_file)

    env = os.environ.copy()
    env["CI"] = "true"
    env["ASSIGNMENT"] = "practice/rotational-cipher"

    install_proc = subprocess.run(
        ["corepack", "yarn", "install", "--immutable"],
        cwd=workspace_dir,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    cmds.append({"command": "corepack yarn install --immutable", "exit_code": install_proc.returncode})
    if install_proc.returncode != 0:
        errors.append(
            f"Root workspace yarn install failed (exit {install_proc.returncode}): {install_proc.stderr.strip()}"
        )
        return {}, test_hash_before, sha256_file(test_file), cmds, errors

    sync_proc = subprocess.run(
        ["corepack", "yarn", "node", "scripts/sync.mjs"],
        cwd=workspace_dir,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    cmds.append(
        {"command": "ASSIGNMENT=practice/rotational-cipher corepack yarn node scripts/sync.mjs", "exit_code": sync_proc.returncode}
    )
    if sync_proc.returncode != 0:
        errors.append(
            f"scripts/sync.mjs failed (exit {sync_proc.returncode}): {sync_proc.stderr.strip()}"
        )
        return {}, test_hash_before, sha256_file(test_file), cmds, errors

    synced_hashes: dict[str, str] = {}
    target_ex = workspace_dir / EXERCISE_REL

    for rel in SYNCED_DIRECT_FILES:
        synced_path = target_ex / rel
        expected_source = workspace_dir / "common" / rel
        if not synced_path.exists():
            errors.append(f"Expected synced file missing: {rel.as_posix()}")
            continue
        synced_hashes[rel.as_posix()] = sha256_file(synced_path)
        if synced_path.read_bytes() != expected_source.read_bytes():
            errors.append(f"Synced file {rel.as_posix()} does not match common/{rel.as_posix()}")

    pkg_path = target_ex / "package.json"
    synced_hashes["package.json"] = sha256_file(pkg_path)
    base_pkg_path = workspace_dir / "exercise-package.json"
    if not base_pkg_path.exists():
        errors.append("Expected generated exercise-package.json missing after sync.")
    else:
        synced_pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
        base_pkg = json.loads(base_pkg_path.read_text(encoding="utf-8"))
        for key in ("scripts", "devDependencies", "packageManager", "engines", "type", "private"):
            if synced_pkg.get(key) != base_pkg.get(key):
                errors.append(f"Synced package.json field {key!r} differs from exercise-package.json.")

    lock_path = target_ex / "yarn.lock"
    synced_hashes["yarn.lock"] = sha256_file(lock_path)
    if lock_path.stat().st_size != 0:
        errors.append("Expected synced yarn.lock to be 0 bytes.")

    test_hash_after = sha256_file(test_file)
    if test_hash_before != test_hash_after:
        errors.append("scripts/sync.mjs unexpectedly modified rotational-cipher.test.ts.")

    return synced_hashes, test_hash_before, test_hash_after, cmds, errors


def run_two_copy_sync_check(
    test_rel: Path = Path("rotational-cipher.test.ts"),
) -> tuple[dict[str, object], list[str]]:
    errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="r47_t002_sync_") as tmp_dir:
        root_tmp = Path(tmp_dir)
        ws_a = root_tmp / "copy_a"
        ws_b = root_tmp / "copy_b"
        ws_a.mkdir()
        ws_b.mkdir()

        hashes_a, test_before_a, test_after_a, cmds_a, err_a = _run_sync_in_temp_workspace(ws_a, test_rel)
        hashes_b, test_before_b, test_after_b, cmds_b, err_b = _run_sync_in_temp_workspace(ws_b, test_rel)
        errors.extend(err_a)
        errors.extend(err_b)

        identical_synced = bool(hashes_a) and hashes_a == hashes_b
        if not identical_synced:
            errors.append("Two-copy scripts/sync.mjs outputs did not match between copy_a and copy_b.")

        result = {
            "sync_entrypoint": "scripts/sync.mjs (ASSIGNMENT=practice/rotational-cipher)",
            "note": "rotational-cipher.test.ts is manually maintained (no test-file generator exists in this track); scripts/sync.mjs deterministically syncs shared exercise config files from common/ and leaves rotational-cipher.test.ts untouched.",
            "identical_synced_outputs": identical_synced,
            "synced_files_checked": sorted(hashes_a.keys()),
            "copy_a_commands": cmds_a,
            "copy_b_commands": cmds_b,
            "test_file_sha256": {
                "copy_a_before": test_before_a,
                "copy_a_after": test_after_a,
                "copy_b_before": test_before_b,
                "copy_b_after": test_after_b,
                "untouched_by_sync": test_before_a == test_after_a == test_before_b == test_after_b,
            },
        }
        return result, errors


def main() -> int:
    summary, toml_errors = validate_toml_and_tests(EXERCISE_DIR)
    sync_result, sync_errors = run_two_copy_sync_check()
    all_errors = toml_errors + sync_errors

    if all_errors:
        for err in all_errors:
            print(f"[FAIL] {err}", file=sys.stderr)
        return 1

    print(
        f"[PASS] R47-T002 course check: {summary['total_uuids']}/10 canonical cases aligned, "
        f"two-copy scripts/sync.mjs deterministic ({len(sync_result['synced_files_checked'])} files), "
        f"rotational-cipher.test.ts untouched, tstyche={summary['tstyche_status']['banner_symbol']}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
