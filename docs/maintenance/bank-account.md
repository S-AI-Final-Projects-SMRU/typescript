# `bank-account` Maintenance Documentation

## Declared Paths and Editor Files

| Role | Path | Source |
| --- | --- | --- |
| Learner stub (`files.solution[0]`) | `exercises/practice/bank-account/bank-account.ts` | `.meta/config.json` (hand-maintained) |
| Reference implementation (`files.example[0]`) | `exercises/practice/bank-account/.meta/proof.ci.ts` | `.meta/config.json` (hand-maintained) |
| Test suite (`files.test[0]`) | `exercises/practice/bank-account/bank-account.test.ts` | `.meta/config.json` (hand-maintained) |
| Editor configuration | `exercises/practice/bank-account/.vscode/extensions.json`, `exercises/practice/bank-account/.vscode/settings.json` | Synced from `common/.vscode/` |

All paths in `exercises/practice/bank-account/.meta/config.json` resolve strictly inside `exercises/practice/bank-account` without parent directory traversal (`..`).

## How the Runner Finds `bank-account.test.ts` and `.meta/proof.ci.ts`

1. **`bank-account.test.ts` discovery (local & CI):**
   - `exercises/practice/bank-account/package.json` defines `"test": "corepack yarn node test-runner.mjs"`.
   - `test-runner.mjs` reads `.meta/config.json` (`flag.tests.jest = true`), runs `corepack yarn lint:types` (`tsc --noEmit -p .` using `tsconfig.json`), and executes `corepack yarn test:implementation` (`jest --no-cache --passWithNoTests`).
   - Jest uses `jest.config.cjs` (`testMatch: ['**/__tests__/**/*.[jt]s?(x)', '**/test/**/*.[jt]s?(x)', '**/?(*.)+(spec|test).[jt]s?(x)']`) to discover `bank-account.test.ts`, which imports `{ BankAccount, ValueError } from './bank-account.ts'`.
2. **`.meta/proof.ci.ts` resolution (CI & verification):**
   - `scripts/helpers.mjs` (`fileConfiguration`) and `work/R47-T008/check.py` (via `tools/course_checks/r47-t008.py`) parse `files` in `.meta/config.json`, resolve `files.example[0]` (`.meta/proof.ci.ts`) and `files.solution[0]` (`bank-account.ts`), and substitute `.meta/proof.ci.ts` over `bank-account.ts` only inside an isolated temporary copy.

## Generated / Synced vs. Hand-Maintained Artifacts

| Artifact(s) | Classification | Mechanism |
| --- | --- | --- |
| `.vscode/*`, `.yarnrc.yml`, `babel.config.cjs`, `eslint.config.mjs`, `jest.config.cjs`, `package.json`, `test-runner.mjs`, `tsconfig.json`, `yarn.lock` | Synced track config | `scripts/sync.mjs` (`corepack yarn sync` from `common/`) |
| `.meta/tests.toml` | Generated / synced metadata | `configlet sync` (from `problem-specifications`) |
| `.docs/instructions.md` | Sourced from `problem-specifications` | `CONTRIBUTING.md` / `configlet sync` |
| `bank-account.ts`, `bank-account.test.ts`, `.meta/proof.ci.ts`, `.meta/config.json` | Hand-maintained | Authored in-repo |

## Reproducing Commands

- Metadata path validation & negative fixture checks:
  ```bash
  python3 tools/course_checks/r47-t008.py
  ```
- Complete coursework verification (metadata checks, 3 invalid fixtures, isolated 15/15 Jest run, `ts.transpileModule` reference probe, and `results.json` generation):
  ```bash
  python3 work/R47-T008/check.py
  ```
