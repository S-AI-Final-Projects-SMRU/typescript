# `rna-transcription` Cost Analysis & Maintenance Notes

## Domain & Input Size Definition

- **Input size (`N`):** Number of DNA nucleotides (`input.length`) in the input strand.
- **Domain:** Variable-length strings over `{A, C, G, T}` (not fixed-size). Invalid characters throw `Error('Invalid input DNA.')`.

## Algorithmic Cost of `toRna` (`.meta/proof.ci.ts`)

- **Time complexity:** `O(N)` — `input.split('')` splits the `N`-character string, and `forEach` performs `N` 4-entry `dictionary` lookups, `N` `=== undefined` checks, and `N` string concatenations (`temp += current`).
- **Space complexity:** `O(N)` auxiliary — `input.split('')` allocates an `N`-element `string[]` before iteration begins (even when an invalid nucleotide causes an early throw inside `forEach`), and `temp` grows to length `N`.

## Supported Input Sizes & Environment-Specific Measurements

Measured via `python3 work/R47-T005/check.py` (Node `v26.14.0`, `5000` calls per sample, `7` repetitions per size, correctness and output-length checksum asserted before and during timing):

| Input Size (`N` nucleotides) | Input / Output Length | Operations per Call | Median Per-Call Time (`ms`) | Median Per-Call Time (`ns`) |
| ---: | ---: | --- | ---: | ---: |
| `1` (`'C'` → `'G'`) | `1` / `1` | 1 split element, 1 lookup, 1 concat | `0.00004082` | `40.82` |
| `12` (`'ACGTGGTCTTAA'` → `'UGCACCAGAAUU'`) | `12` / `12` | 12 split elements, 12 lookups, 12 concats | `0.00012889` | `128.89` |
| `120` (`'ACGTGGTCTTAA'.repeat(10)`) | `120` / `120` | 120 split elements, 120 lookups, 120 concats | `0.00097801` | `978.01` |

- **Separated startup & compilation time:** TypeScript `ts.transpileModule` took `15.64 ms` and ESM module import took `0.50 ms` (recorded in `work/R47-T005/results.json`), completely separate from the per-call timings above.

## Limitations of the Conclusion

- These timings are **environment-specific measurements** (subject to V8/JIT optimization, string-concatenation tuning, and host load), **not** formal proof of asymptotic complexity.
- No optimization or speedup is claimed.

## Reproducing Command

```bash
python3 work/R47-T005/check.py
```
