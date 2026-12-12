# Hints

## Comparing Two Approaches for Run-Length Encoding

### 1. Regex Backreference Approach (`.meta/proof.ci.ts`)
The maintained reference implementation uses regular expressions with capture groups and backreferences:
- **Encoding:** Matches a character `([\w\s])` followed by zero or more identical characters (`\1*`), replacing each run with `length + char` when `length > 1`, or just `char` when `length === 1`.
- **Decoding:** Matches a digit sequence followed by a character `(\d+)(\w|\s)` and expands it using `new Array(Number(repeats) + 1).join(char)`.

### 2. Iterative Single-Pass Scan (Alternative)
Instead of regular expressions, you can scan the string once from left to right with explicit state:

```text
encode(plaintext):
  if plaintext is empty: return ""
  runChar = plaintext[0]
  runCount = 1
  output = []
  for each remaining character ch in plaintext:
    if ch == runChar:
      runCount += 1
    else:
      append (runCount > 1 ? str(runCount) + runChar : runChar) to output
      runChar = ch
      runCount = 1
  append final run to output
  return join(output)
```

```text
decode(cypher):
  countDigits = ""
  output = []
  for each character ch in cypher:
    if ch is '0'..'9':
      countDigits += ch
    else:
      repeats = countDigits is non-empty ? Number(countDigits) : 1
      append repeat(ch, repeats) to output
      countDigits = ""
  return join(output)
```

## Worked Examples

1. **Empty string (`""` → `""`):**
   - Zero characters means zero runs are emitted by `encode('')`, and `decode('')` returns `""`.
2. **Single characters only (`"XYZ"` → `"XYZ"`):**
   - `'X'`, `'Y'`, and `'Z'` each have `runCount === 1`, so no count prefix is emitted (`"XYZ"`).
3. **String with no single characters (`"AABBBCCCC"` → `"2A3B4C"`):**
   - `'A'` repeats twice (`"2A"`), `'B'` repeats three times (`"3B"`), and `'C'` repeats four times (`"4C"`).

## Trade-Offs

- **When the regex approach is clearer:** Very concise (a few lines) when the input alphabet matches `\w` and `\s`. However, it allocates a matched substring for every run and a temporary `Array(repeats + 1)` during decoding.
- **When the single-pass scan is clearer:** Makes loop boundaries and multi-digit count accumulation explicit, avoids regex engine overhead and temporary `Array(n + 1)` allocations, and works uniformly on any character without regex escaping—at the cost of slightly more code to manage the final run flush.
