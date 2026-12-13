# `two-fer` Isolated Runner & Maintenance Notes

## Metadata Path Resolution

`exercises/practice/two-fer/.meta/config.json` declares:

- **`files.solution`:** `two-fer.ts` (unsolved learner stub)
- **`files.test`:** `two-fer.test.ts` (Jest suite with 3 cases: `no name given`, `a name given`, `another name given`)
- **`files.example`:** `.meta/proof.ci.ts` (maintained reference implementation)

`tools/course_checks/r47-t009.py` parses `.meta/config.json`, rejects absolute paths or `..` parent traversal, and verifies every declared file resolves inside `exercises/practice/two-fer`.

## Single-Pass Isolated Execution & Failure Propagation

- Each scenario runs inside a fresh `tempfile.TemporaryDirectory` copy of `exercises/practice/two-fer` (including dotfiles) and deletes the temporary directory on exit (`cleaned_up: true`).
- Inside the temporary copy only, the runner substitutes the reference over `two-fer.ts`, enables all `xit`/`xtest` cases, and appends `--json --outputFile=jest-results.json` to `scripts["test:implementation"]` in the temporary `package.json`.
- Running the primary `package.json` `test` script (`corepack yarn node test-runner.mjs`, with `CI=true` and `JEST_WATCH=false`) executes Jest **once** and writes structured JSON (`numTotalTests`, `numPassedTests`, `numFailedTests`, `numPendingTests`).
- **Zero-test rejection:** Even though `jest --passWithNoTests` exits `0` when 0 tests exist, the runner inspects `numTotalTests` from `jest-results.json` and rejects `numTotalTests == 0`.
- **Failure propagation:** Any non-zero child exit code or assertion failure is propagated directly without hardcoding a specific non-zero exit code.

## Protected File Integrity

Before and after every scenario (including failing and empty-test runs), SHA-256 hashes are recorded for all five protected files:
- `two-fer.ts`
- `two-fer.test.ts`
- `.meta/config.json`
- `.meta/proof.ci.ts`
- `.meta/tests.toml`

## Reproducing Commands

- Reusable isolated runner (real reference check):
  ```bash
  python3 tools/course_checks/r47-t009.py
  ```
- Complete coursework verification (real reference, deliberately failing reference, empty test selection, and `ts.transpileModule` probe):
  ```bash
  python3 work/R47-T009/check.py
  ```
