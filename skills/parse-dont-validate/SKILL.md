---
name: parse-dont-validate
description: Parse untrusted input at system boundaries into domain types that make invalid states unrepresentable. Use when handling or validating CLI args, HTTP/API payloads, files, env vars, or config, or when replacing primitive types and repeated validation checks across callers.
---

# Parse, don't validate

At the boundary, convert raw input into a domain type whose constructor establishes its structural
invariants. Everything past the boundary takes the domain type and trusts those guarantees.

1. Find where the raw value enters.
2. Define the narrowest type that holds only valid values (`AccountId`, `NonEmpty<Vec<_>>`, `Port`).
3. Construct it once, at the boundary, returning a typed error.
4. Name the domain type explicitly in downstream signatures (use annotations in Python). Remove
   duplicate checks only for invariants guaranteed for the value's lifetime. Keep live authorization, revocation, and expiration checks
   at the point of use; parsing is not proof of current permission.

Done when: no function past the boundary takes the raw form, stable invariant checks do not repeat,
and checks against changing state remain where needed.

Yields to: simplicity — a single call site with a trivial check stays a check until a second caller
needs the same guarantee.

In the wild:
- Alexis King, [Parse, don't validate](https://lexi-lambda.github.io/blog/2019/11/05/parse-don-t-validate/) — the source.
- Rust: `std::str::from_utf8(&[u8]) -> Result<&str, Utf8Error>` — a `&str` is proof of valid UTF-8,
  so nothing downstream checks again. `NonZeroU32::new(u32) -> Option<NonZeroU32>` does the same for zero.
- Go: `netip.ParseAddr(string) (netip.Addr, error)` — callers hold an `Addr`, never a string to re-parse.
- TypeScript: zod's `schema.parse(input)` returns the typed value or throws.
- Python: pydantic's `Model.model_validate(data)` returns a model instance or raises `ValidationError`.

Before and after: [references/rust.md](references/rust.md).
