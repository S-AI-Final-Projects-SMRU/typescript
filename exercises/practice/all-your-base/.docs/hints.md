# Hints

## Walkthrough of Selected Examples

In positional notation, each digit in a base-$b$ sequence is multiplied by $b^{\text{position}}$, where position `0` is the rightmost (least significant) digit.

### 1. Single bit one to decimal

- **Input:** `convert([1], 2, 10)`
- **Expected output:** `[1]`
- **Why:** The input digit is `1` at position `0`. Its value is `1 × 2⁰ = 1`. In base 10, the value `1` is represented as `[1]`.

### 2. Binary to single decimal

- **Input:** `convert([1, 0, 1], 2, 10)`
- **Expected output:** `[5]`
- **Why:** Evaluating each digit by its power of `2` from left to right gives:
  `1 × 2² + 0 × 2¹ + 1 × 2⁰ = 4 + 0 + 1 = 5`
  In base 10, `5` is a single digit, so the expected output is `[5]`.

### 3. Single decimal to binary

- **Input:** `convert([5], 10, 2)`
- **Expected output:** `[1, 0, 1]`
- **Why:** The base-10 input `[5]` represents `5 × 10⁰ = 5`. Expressed in base 2:
  `5 = 1 × 2² + 0 × 2¹ + 1 × 2⁰`
  Reading the coefficients from most significant to least significant gives `[1, 0, 1]`.

## TypeScript Representation and Digit Ordering

- Both the input digits and the returned result are `number[]`, where each element is a single digit in the corresponding base.
- Digits are ordered from **most significant** (index `0`) to **least significant** (last element).
- The returned array must preserve this most-significant-first ordering as established by the exercise specification and test suite.

## Decision Table

The table below maps input conditions to their required outcomes based on the positional notation specification and the actual test assertions in `all-your-base.test.ts`:

| Condition | Example Test Input | Expected Result | Basis |
| --- | --- | --- | --- |
| Valid bases ($\ge 2$), single zero | `convert([0], 10, 2)` | `[0]` | Demonstrated by test (`single zero`) |
| Valid bases ($\ge 2$), single-bit / single-digit conversions | `convert([1], 2, 10)`<br>`convert([1, 0, 1], 2, 10)`<br>`convert([5], 10, 2)` | `[1]`<br>`[5]`<br>`[1, 0, 1]` | Established by positional notation specification and demonstrated by tests (`single bit one to decimal`, `binary to single decimal`, `single decimal to binary`) |
| Valid bases ($\ge 2$), multi-digit conversions across bases | `convert([1, 0, 1, 0, 1, 0], 2, 10)`<br>`convert([4, 2], 10, 2)`<br>`convert([1, 1, 2, 0], 3, 16)`<br>`convert([2, 10], 16, 3)`<br>`convert([3, 46, 60], 97, 73)` | `[4, 2]`<br>`[1, 0, 1, 0, 1, 0]`<br>`[2, 10]`<br>`[1, 1, 2, 0]`<br>`[6, 10, 45]` | Established by positional notation specification and demonstrated by tests (`binary to multiple decimal`, `decimal to binary`, `trinary to hexadecimal`, `hexadecimal to trinary`, `15-bit integer`) |
| Input base is `1`, `0`, or negative | `convert([], 1, 10)`<br>`convert([], 0, 10)`<br>`convert([1], -2, 10)` | Throws `Error('Wrong input base')` | Demonstrated by tests (`first base is one`, `first base is zero`, `first base is negative`) |
| Both bases are negative | `convert([1], -2, -7)` | Throws `Error('Wrong input base')` | Demonstrated by test (`both bases are negative`) |
| Output base is `1`, `0`, negative, or non-integer (`2.5`) | `convert([1, 0, 1, 0, 1, 0], 2, 1)`<br>`convert([7], 10, 0)`<br>`convert([1], 2, -7)`<br>`convert([0], 3, 2.5)` | Throws `Error('Wrong output base')` | Demonstrated by tests (`second base is one`, `second base is zero`, `second base is negative`, `wrong output_base base not integer`) |
| Empty digit list | `convert([], 2, 10)` | Throws `Error('Input has wrong format')` | Demonstrated by test (`empty list`) |
| Multiple zeros or leading zeros | `convert([0, 0, 0], 10, 2)`<br>`convert([0, 6, 0], 7, 10)` | Throws `Error('Input has wrong format')` | Demonstrated by tests (`multiple zeros`, `leading zeros`) |
| Negative digit or digit $\ge$ `inputBase` | `convert([1, -1, 1, 0, 1, 0], 2, 10)`<br>`convert([1, 2, 1, 0, 1, 0], 2, 10)` | Throws `Error('Input has wrong format')` | Demonstrated by tests (`negative digit`, `invalid positive digit`) |

## Unspecified Behavior (Outside the Exercise Contract)

The exercise specification and `all-your-base.test.ts` do not define expected behavior for inputs outside the contract above, including:

- Non-integer digits in the `digits` array (e.g., `[1.5]`)
- Non-array `digits` or non-number runtime arguments (the stub types parameters as `unknown`, while tests only pass `number[]` and `number`)
- `NaN`, `Infinity`, or `-Infinity` values
- Numbers exceeding JavaScript's safe integer range (`Number.MAX_SAFE_INTEGER`)

No additional error messages, type coercion, validation ordering, or output guarantees are required for these unspecified inputs.
