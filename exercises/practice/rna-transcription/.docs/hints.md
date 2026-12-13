# Hints

## Cost of `toRna` in `.meta/proof.ci.ts`

In `.meta/proof.ci.ts`, input size is measured as `N = input.length`, the number of DNA nucleotides in the input strand.

- **Algorithm work (`O(N)` time, `O(N)` auxiliary space):**
  1. `dictionary` is a constant 4-entry lookup table (`G → C`, `C → G`, `T → A`, `A → U`).
  2. `input.split('')` allocates an `N`-element array of single-character strings.
  3. `forEach` iterates `N` times, performing one `dictionary[element]` lookup, one `=== undefined` check, and one string concatenation (`temp += current`) per nucleotide.
  4. On invalid input (such as `'U'`, `'XXX'`, or `'ACGTXXXCTTAA'`), `toRna` still allocates the `N`-element `split('')` array before throwing `Error('Invalid input DNA.')` on the first invalid nucleotide.
- **Process startup & compilation vs. algorithm work:**
  - Node.js process startup, TypeScript transpilation, and Jest test-runner setup are fixed per-run overhead and are measured separately from `toRna` execution.
  - No optimization or speedup is claimed; see `docs/maintenance/rna-transcription.md` and `work/R47-T005/results.json` for environment-specific per-call measurements across `N = 1`, `N = 12`, and `N = 120`.
