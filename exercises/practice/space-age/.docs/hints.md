# Hints

## Static vs. Runtime Validation (`keyof typeof`)

In `.meta/proof.ci.ts`, the reference implementation stores the orbital periods in an object literal (`EARTH_TO_OTHER_PLANETS`) and types the `planet` parameter as:

`planet: keyof typeof EARTH_TO_OTHER_PLANETS`

This uses **static (compile-time) validation** via TypeScript's [`keyof` Type Operator](https://www.typescriptlang.org/docs/handbook/2/keyof-types.html) and [`typeof` Type Operator](https://www.typescriptlang.org/docs/handbook/2/typeof-types.html), rather than union narrowing or `readonly` inputs:

- `typeof EARTH_TO_OTHER_PLANETS` extracts the object's static type.
- `keyof` produces the union of its 8 planet keys (`'mercury' | 'venus' | 'earth' | 'mars' | 'jupiter' | 'saturn' | 'uranus' | 'neptune'`).
- Valid calls such as `age('earth', 1000000000)` (`31.69`), `age('mercury', 2134835688)` (`280.88`), and `age('venus', 189839836)` (`9.78`) are checked at compile time.
- Because TypeScript enforces valid planet names statically, `"invalid planet causes error"` is excluded (`include = false`) in `.meta/tests.toml`, and the reference implementation performs **no runtime validation** on `planet`.

## Standalone Micro-Example

```ts
const SCALE = { a: 2, b: 4 }

function scaleValue(key: keyof typeof SCALE, n: number): number {
  return n * SCALE[key]
}

const validResult = scaleValue('a', 10)
```

Here, `validResult` evaluates to `20`, and `tsc` accepts `'a'` because `'a'` is a key of `SCALE`.

## Contrasting Pitfall: Type Assertions Bypass Static Checks

If you pass an unrecognized key directly:

```ts
scaleValue('unknown', 10)
```

TypeScript **rejects** `scaleValue('unknown', 10)` during type-checking because `'unknown'` is not assignable to `'a' | 'b'`.

However, if a caller uses a type assertion to bypass the compile-time restriction:

```ts
const pitfallResult = scaleValue('unknown' as keyof typeof SCALE, 10)
```

- `scaleValue('unknown' as keyof typeof SCALE, 10)` compiles without error, bypassing the static check.
- Type assertions are erased at runtime and do **not** validate the input.
- At runtime, `SCALE['unknown']` evaluates to `undefined`, so `10 * undefined` produces `NaN` (`pitfallResult` is `NaN`) instead of throwing an error.
