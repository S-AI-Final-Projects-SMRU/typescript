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

## Note on Test Generation & Two-Copy Verification

- This TypeScript track has **no per-exercise template or test-file generator** that produces `rotational-cipher.test.ts`. Neither `scripts/sync.mjs` nor `configlet sync` generates `.test.ts` files.
- Because `rotational-cipher.test.ts` is manually maintained (with no generated timestamp comments), literal test-file regeneration cannot be automated in this repository.
- Instead, `work/R47-T002/check.py` performs a **deterministic two-copy consistency check**: it prepares two fresh temporary copies of the exercise, enables all `xit`/`xtest` cases, and verifies that all 10 canonical cases in `.meta/tests.toml` align 1-to-1 with the 10 Jest test cases in `rotational-cipher.test.ts` (0 dropped cases).

## Source Mapping for the Three Anchor Cases

| Test Case | `.meta/tests.toml` UUID | `rotational-cipher.test.ts` Assertion | `.meta/proof.ci.ts` Behavior |
| --- | --- | --- | --- |
| `rotate a by 1` | `7ee352c6-e6b0-4930-b903-d09943ecb8f5` | `it('rotate a by 1', ...)` (lines 5–8): `expect(rotate('a', 1)).toEqual('b')` | `((charCode - caseCharCode + 1) % 26) + caseCharCode` shifts `'a'` (97) to `'b'` (98) |
| `rotate a by 26, same output as input` | `edf0a733-4231-4594-a5ee-46a4009ad764` | `xit('rotate a by 26, same output as input', ...)` (lines 10–13): `expect(rotate('a', 26)).toEqual('a')` | `(0 + 26) % 26 === 0`, returning `'a'` unchanged |
| `rotate a by 0, same output as input` | `74e58a38-e484-43f1-9466-877a7515e10f` | `xit('rotate a by 0, same output as input', ...)` (lines 15–18): `expect(rotate('a', 0)).toEqual('a')` | `(0 + 0) % 26 === 0`, returning `'a'` unchanged |

## Reproducing Commands

- Full isolated verification (TOML alignment, two-copy consistency check, `ts.transpileModule` reference probe, and Jest suite):
  ```bash
  python3 work/R47-T002/check.py
  ```
- Exercise test runner (used by `check.py` inside an isolated temporary copy with `.meta/proof.ci.ts` substituted and `xit` enabled):
  ```bash
  CI=true JEST_WATCH=false corepack yarn node test-runner.mjs
  ```
