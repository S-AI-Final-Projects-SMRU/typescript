#!/usr/bin/env python3
"""Reusable metadata and path-validation checker for R47-T008 (bank-account)."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True

REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_DIR = REPO_ROOT / "exercises" / "practice" / "bank-account"
EDITOR_FILES = [
    Path(".vscode/extensions.json"),
    Path(".vscode/settings.json"),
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


def validate_config_files(
    exercise_dir: Path = EXERCISE_DIR,
) -> tuple[dict[str, list[Path]], dict[str, object], list[str]]:
    """Parse .meta/config.json files object, reject traversal/escapes, verify existence."""
    errors: list[str] = []
    resolved_paths: dict[str, list[Path]] = {
        "solution": [],
        "test": [],
        "example": [],
        "editor": [],
    }

    config_path = exercise_dir / ".meta" / "config.json"
    if not config_path.is_file():
        errors.append(f"Missing config.json at {config_path}")
        return resolved_paths, {"valid": False, "declared": {}, "editor_files": []}, errors

    config = json.loads(config_path.read_text(encoding="utf-8"))
    files_obj = config.get("files")
    if not isinstance(files_obj, dict):
        errors.append("Missing or invalid 'files' object in .meta/config.json")
        return resolved_paths, {"valid": False, "declared": {}, "editor_files": []}, errors

    base_resolved = exercise_dir.resolve()
    declared_summary: dict[str, list[str]] = {}

    for key in ("solution", "test", "example"):
        entries = files_obj.get(key)
        if not isinstance(entries, list) or not entries:
            errors.append(f"Missing or empty files.{key} in .meta/config.json")
            continue
        declared_summary[key] = []
        for raw_entry in entries:
            if not isinstance(raw_entry, str) or not raw_entry.strip():
                errors.append(f"Invalid path entry in files.{key}: {raw_entry!r}")
                continue
            rel = Path(raw_entry)
            if rel.is_absolute() or ".." in rel.parts:
                errors.append(
                    f"Rejected parent traversal or absolute path in files.{key}: {raw_entry!r}"
                )
                continue
            candidate = (exercise_dir / rel).resolve()
            if not candidate.is_relative_to(base_resolved):
                errors.append(
                    f"Path in files.{key} escapes exercise directory: {raw_entry!r}"
                )
                continue
            if not candidate.is_file():
                errors.append(
                    f"Declared file in files.{key} does not exist: {raw_entry!r}"
                )
                continue
            resolved_paths[key].append(rel)
            declared_summary[key].append(rel.as_posix())

    editor_entries = files_obj.get("editor")
    if editor_entries is not None:
        if not isinstance(editor_entries, list):
            errors.append("Invalid non-list files.editor in .meta/config.json")
        else:
            declared_summary["editor"] = []
            for raw_entry in editor_entries:
                rel = Path(str(raw_entry))
                if rel.is_absolute() or ".." in rel.parts:
                    errors.append(
                        f"Rejected parent traversal or absolute path in files.editor: {raw_entry!r}"
                    )
                    continue
                candidate = (exercise_dir / rel).resolve()
                if not candidate.is_relative_to(base_resolved) or not candidate.is_file():
                    errors.append(
                        f"Declared file in files.editor missing or outside exercise: {raw_entry!r}"
                    )
                    continue
                resolved_paths["editor"].append(rel)
                declared_summary["editor"].append(rel.as_posix())

    editor_checked: list[str] = []
    for editor_rel in EDITOR_FILES:
        candidate = (exercise_dir / editor_rel).resolve()
        if not candidate.is_relative_to(base_resolved) or not candidate.is_file():
            errors.append(f"Editor file missing or outside exercise: {editor_rel.as_posix()}")
        else:
            if editor_rel not in resolved_paths["editor"]:
                resolved_paths["editor"].append(editor_rel)
            editor_checked.append(editor_rel.as_posix())

    summary = {
        "valid": len(errors) == 0,
        "declared": declared_summary,
        "editor_files": editor_checked,
    }
    return resolved_paths, summary, errors


def run_negative_fixtures(
    exercise_dir: Path = EXERCISE_DIR,
) -> tuple[list[dict[str, object]], list[str]]:
    """Test missing-reference, missing-test, and outside-exercise-path fixtures in temp copies."""
    errors: list[str] = []
    fixtures = [
        {
            "name": "missing_reference",
            "field": "example",
            "value": [".meta/missing-proof.ci.ts"],
            "expected_substring": "does not exist",
        },
        {
            "name": "missing_test",
            "field": "test",
            "value": ["missing.test.ts"],
            "expected_substring": "does not exist",
        },
        {
            "name": "outside_exercise_path",
            "field": "solution",
            "value": ["../outside.ts"],
            "expected_substring": "parent traversal",
        },
    ]

    results: list[dict[str, object]] = []
    with tempfile.TemporaryDirectory(prefix="r47_t008_fixtures_") as tmp_dir:
        for fixture in fixtures:
            tmp_ex = Path(tmp_dir) / str(fixture["name"])
            shutil.copytree(exercise_dir, tmp_ex)
            cfg_path = tmp_ex / ".meta" / "config.json"
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            cfg["files"][str(fixture["field"])] = fixture["value"]
            cfg_path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")

            _, _, fix_errors = validate_config_files(tmp_ex)
            expected_sub = str(fixture["expected_substring"])
            matched = any(expected_sub in e for e in fix_errors)
            failed_as_expected = len(fix_errors) > 0 and matched
            if not failed_as_expected:
                errors.append(
                    f"Negative fixture {fixture['name']!r} did not fail with {expected_sub!r}: {fix_errors}"
                )
            results.append(
                {
                    "fixture": fixture["name"],
                    "mutated_field": f"files.{fixture['field']}",
                    "mutated_value": fixture["value"],
                    "failed_as_expected": failed_as_expected,
                    "errors": fix_errors,
                }
            )

    return results, errors


def main() -> int:
    _, summary, val_errors = validate_config_files(EXERCISE_DIR)
    fixture_results, fix_errors = run_negative_fixtures(EXERCISE_DIR)
    all_errors = val_errors + fix_errors

    if all_errors:
        for err in all_errors:
            print(f"[FAIL] {err}", file=sys.stderr)
        return 1

    print(
        f"[PASS] R47-T008 course check: real config.json valid "
        f"({len(summary['declared'])} file groups + {len(summary['editor_files'])} editor files), "
        f"{len(fixture_results)}/3 negative fixtures rejected as expected."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
