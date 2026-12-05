---
name: make-the-change-easy
description: Preparatory refactoring and code-smell cleanup in small green steps, keeping structural and behavior changes separate. Use before a feature or bug fix that would require scattered edits, a threaded flag, duplicated logic, or a special case, or when asked to refactor, simplify, clean up, or review a diff for smells.
---

# Make the change easy, then make the easy change

Kent Beck: "for each desired change, make the change easy (warning: this may be hard), then make the
easy change." Keep structural refactoring and behavior changes apart.

## Preparatory refactoring (before a feature or fix)

1. Write down the edit you wish you could make: the one-place change.
2. Name the smells blocking it from Fowler's catalog (e.g. Duplicated Code, Divergent Change,
   Shotgun Surgery, Feature Envy, Long Parameter List, Primitive Obsession, Repeated Switches,
   Data Clumps) — the smell picks the named refactoring.
3. Refactor in small steps, one named refactoring at a time, tests green and unchanged after each
   step.
4. Make the behavior change as one small, local edit, test first.

## Reviewing a diff or cleaning up code

1. List each smell by Fowler's catalog name with its location.
2. When editing is in scope, apply one named refactoring at a time with tests green between steps.
   For Primitive Obsession at a trust boundary, see `parse-dont-validate`.
3. Report every smell left untouched — especially those outside scope — with its reason.

## Boundaries

- **Done when:** refactor steps leave tests unchanged and green, any behavior change is a small
  local diff, and every smell found is either refactored or reported with a reason.
- **Commits:** keep the refactor and behavior change distinguishable. Commit them separately only
  when the user or calling workflow explicitly authorizes commits; loading this skill alone does
  not authorize them.
- **Yields to surgical scope:** refactor only what the task touches; smells outside scope are
  reported, not fixed.

In the wild:
- Martin Fowler, [An example of preparatory refactoring](https://martinfowler.com/articles/preparatory-refactoring-example.html)
- Fowler, *Refactoring* (2nd ed.), chapters 1 & 3 — [refactoring.com/catalog](https://refactoring.com/catalog/)
