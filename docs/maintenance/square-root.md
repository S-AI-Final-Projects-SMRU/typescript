# `square-root` Canonical-Case Decisions

## Inclusion Summary

- **Before:** 6 included, 0 excluded
- **After:** 6 included, 0 excluded

All six canonical cases in `exercises/practice/square-root/.meta/tests.toml` omit `include` (which means included by default) and match the six test cases in `exercises/practice/square-root/square-root.test.ts`. No cases are excluded.

## Canonical UUID Mapping Table

| UUID | Test Name | Input | Expected Output | Relevant TypeScript Operation (`.meta/proof.ci.ts`) | Inclusion Status |
| --- | --- | ---: | ---: | --- | --- |
| `9b748478-7b0a-490c-b87a-609dacf631fd` | `root of 1` | `1` | `1` | Explicit base-case guard `if (radicand === 1) { return 1 }` (avoids `Math.floor(1 / 2) === 0` division by zero) | Included (active `it` in `square-root.test.ts`) |
| `7d3aa9ba-9ac6-4e93-a18b-2e8b477139bb` | `root of 4` | `4` | `2` | Initial `guess = Math.floor(4 / 2)` (`2`) converges in the `Math.floor((guess + radicand / guess) / 2)` loop | Included (`xit` in learner stub; passes when enabled) |
| `6624aabf-3659-4ae0-a1c8-25ae7f33c6ef` | `root of 25` | `25` | `5` | Initial `guess = Math.floor(25 / 2)` (`12`) converges to `5` over multiple `Math.floor((guess + radicand / guess) / 2)` iterations | Included (`xit` in learner stub; passes when enabled) |
| `93beac69-265e-4429-abb1-94506b431f81` | `root of 81` | `81` | `9` | `Math.floor((guess + radicand / guess) / 2)` converges from `40` to `9` within 10 iterations | Included (`xit` in learner stub; passes when enabled) |
| `fbddfeda-8c4f-4bc4-87ca-6991af35360e` | `root of 196` | `196` | `14` | `Math.floor((guess + radicand / guess) / 2)` converges from `98` to `14` within 10 iterations | Included (`xit` in learner stub; passes when enabled) |
| `c03d0532-8368-4734-a8e0-f96a9eb7fc1d` | `root of 65025` | `65025` | `255` | `Math.floor((guess + radicand / guess) / 2)` converges from `32512` to `255` within 10 iterations | Included (`xit` in learner stub; passes when enabled) |

## Rationale for Selected UUIDs

1. **`9b748478-7b0a-490c-b87a-609dacf631fd` (`root of 1`)**: Kept included and active by default (`it('root of 1', ...)`). In `.meta/proof.ci.ts`, `radicand === 1` is handled by an early `return 1` because `Math.floor(1 / 2)` would initialize `guess` to `0` and cause `radicand / guess` to divide by zero.
2. **`7d3aa9ba-9ac6-4e93-a18b-2e8b477139bb` (`root of 4`)**: Kept included. It covers the smallest even perfect square greater than `1`, where `guess = Math.floor(4 / 2)` starts directly at `2` and remains `2` through the `Math.floor((guess + radicand / guess) / 2)` loop.
3. **`6624aabf-3659-4ae0-a1c8-25ae7f33c6ef` (`root of 25`)**: Kept included. It covers an odd perfect square where `Math.floor(25 / 2)` starts at `12` and requires multiple integer-floored Newton iterations (`12 -> 7 -> 5`) to reach `5`.
