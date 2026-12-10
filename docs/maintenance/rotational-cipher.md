# `rotational-cipher` Maintenance Documentation

## File Classification

| File(s) | Classification | Verified Source / Mechanism |
| --- | --- | --- |
| `.meta/tests.toml` | Synced / generated metadata | `configlet sync` (explicitly stated in `.meta/tests.toml` header) |
| `.docs/instructions.md` | Sourced / synced from `problem-specifications` | `CONTRIBUTING.md` (copied from `problem-specifications`; `.github/workflows/run-configlet-sync.yml` invokes `exercism/github-actions/.github/workflows/configlet-sync.yml@main`) |
| `package.json`, `tsconfig.json`, `jest.config.cjs`, `babel.config.cjs`, `eslint.config.mjs`, `test-runner.mjs`, `.yarnrc.yml`, `.vscode/*`, `yarn.lock` | Synced track config | `scripts/sync.mjs` (`corepack yarn sync` from `common/`) |
| `rotational-cipher.test.ts` | Manually maintained | Hand-authored Jest suite (10 cases) |
| `rotational-cipher.ts` | Manually maintained | Unsolved learner stub |
| `.meta/proof.ci.ts` | Manually maintained | Reference implementation |
| `.meta/config.json` | Manually maintained | Exercise metadata & file paths |

## Note on Test Generation & Two-Copy Sync Verification

- This TypeScript track has **no per-exercise template or test-file generator** that produces `rotational-cipher.test.ts`. Neither `scripts/sync.mjs` nor `configlet sync` generates `.test.ts` files.
- `rotational-cipher.test.ts` is manually maintained, with `.meta/tests.toml` serving as the canonical UUID/description metadata source.
- To verify the repository's actual sync mechanism meaningfully without pretending to regenerate `.test.ts`, `tools/course_checks/r47-t002.py` (reused by `work/R47-T002/check.py`):
  1. Runs `ASSIGNMENT=practice/rotational-cipher corepack yarn node scripts/sync.mjs` in **two fresh temporary workspace copies** (`copy_a`, `copy_b`), comparing all synced outputs (`.vscode/*`, `.yarnrc.yml`, `babel.config.cjs`, `eslint.config.mjs`, `jest.config.cjs`, `test-runner.mjs`, `tsconfig.json`, `package.json`, `yarn.lock`) against each other and against their expected sources (`common/*` and `exercise-package.json`).
  2. Records the before-and-after SHA-256 hash of `rotational-cipher.test.ts` in both copies to demonstrate that `scripts/sync.mjs` leaves the manually maintained test file untouched.
  3. Validates 1-to-1 alignment between all 10 canonical UUID descriptions in `.meta/tests.toml` and the 10 Jest cases in `rotational-cipher.test.ts` (0 dropped cases).

## Why `test-runner.mjs` Prints `[tests] tstyche: ❌`

- In `exercises/practice/rotational-cipher/test-runner.mjs` (lines 60–64), `[tests] tsc: ✅, tstyche: ❌, jest: ✅,` is a **configuration capability banner** printed before any tests run.
- It reads `config.custom['flag.tests.tstyche']` from `exercises/practice/rotational-cipher/.meta/config.json`, which is explicitly set to `false` (`"flag.tests.tstyche": false`).
- Because this flag is `false`, `test-runner.mjs` skips `corepack yarn test:types` altogether. The `❌` symbol means Tstyche type-testing is **intentionally disabled** for this exercise—it is **not** a test failure.

## Source Mapping for the Three Anchor Cases

| Test Case | `.meta/tests.toml` UUID | `rotational-cipher.test.ts` Assertion | `.meta/proof.ci.ts` Behavior |
| --- | --- | --- | --- |
| `rotate a by 1` | `7ee352c6-e6b0-4930-b903-d09943ecb8f5` | `it('rotate a by 1', ...)` (lines 5–8): `expect(rotate('a', 1)).toEqual('b')` | `((charCode - caseCharCode + 1) % 26) + caseCharCode` shifts `'a'` (97) to `'b'` (98) |
| `rotate a by 26, same output as input` | `edf0a733-4231-4594-a5ee-46a4009ad764` | `xit('rotate a by 26, same output as input', ...)` (lines 10–13): `expect(rotate('a', 26)).toEqual('a')` | `(0 + 26) % 26 === 0`, returning `'a'` unchanged |
| `rotate a by 0, same output as input` | `74e58a38-e484-43f1-9466-877a7515e10f` | `xit('rotate a by 0, same output as input', ...)` (lines 15–18): `expect(rotate('a', 0)).toEqual('a')` | `(0 + 0) % 26 === 0`, returning `'a'` unchanged |

## Reproducing Commands

- Reusable course check (TOML/test alignment, two-copy `scripts/sync.mjs` check, and Tstyche config check):
  ```bash
  python3 tools/course_checks/r47-t002.py
  ```
- Complete coursework verification (also runs isolated Jest suite and `ts.transpileModule` probe, writing `work/R47-T002/results.json`):
  ```bash
  python3 work/R47-T002/check.py
  ```
