# Hints

## Understanding the `Null` and `Cons` List Contract

In a linked-node implementation of `list-ops`, an empty list and a non-empty list have distinct responsibilities:

- **`Null` (empty sentinel):** Represents the empty list (`length() === 0`). Appending `other` to an empty list returns `other` directly.
- **`Cons` (non-empty node):** Holds a `value` and a `next` reference (defaulting to `Null`). Appending `other` to a `Cons` list must preserve all items in `this` and then attach every item of `other` in order—even when `other` is `Null`.

## Minimal Diagnostic Input & Mutant Pitfall

Consider the minimal non-empty-to-empty `append` call:

```ts
List.create(1).append(List.create())
```

- **Expected result:** `[1]` (a single-element list containing `1`).
- **Pitfall (`Cons.append` returning `other`):** If `Cons.append(other)` ignores `this` and returns `other`:
  - `empty lists` (`List.create().append(List.create())` → `[]`) still passes because `Null.append(Null)` returns `Null`.
  - `list to empty list` (`List.create().append(List.create(1, 2, 3, 4))` → `[1, 2, 3, 4]`) still passes because `Null.append(list2)` returns `list2`.
  - **`empty list to list`** (`List.create(1, 2, 3, 4).append(List.create())`) calls `Cons.append(Null)` and returns `[]` instead of `[1, 2, 3, 4]`, failing the assertion.

Using `List.create(1).append(List.create())` is the smallest input allowed by the specification that catches this `Cons.append` defect immediately.
