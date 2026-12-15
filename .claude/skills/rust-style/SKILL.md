---
name: rust-style
description: Rust coding standards based on rustfmt, Clippy, and the Rust API Guidelines. Use when writing or reviewing Rust code.
---

# Rust style

Sources: https://rust-lang.github.io/api-guidelines/ and https://doc.rust-lang.org/stable/style-guide/
**Precedence**: the repo's CLAUDE.md, `rustfmt.toml`, and `clippy.toml` win.

- **Format and lint**: `cargo fmt` is mandatory; `cargo clippy --all-targets -- -D warnings` must be clean. Use a scoped `#[allow(...)]` with a comment only when needed.
- **Naming**: `snake_case` for functions and modules, `UpperCamelCase` for types and traits, `SCREAMING_SNAKE_CASE` for consts. Conversions: `as_` (cheap borrow), `to_` (expensive), `into_` (consumes).
- **Errors**: return `Result`; propagate with `?`. Libraries define error types (`thiserror` if the repo uses it); binaries may use `anyhow` with `.context(...)`.
- **No `unwrap()`/`expect()`** in library code or on input-driven paths. `expect("why this can't fail")` only for true invariants.
- **Ownership**: take `&str`/`&[T]` over `String`/`Vec<T>` in parameters; clone only when needed and visible.
- **`unsafe`**: avoid it. When needed, keep the block minimal and add a `// SAFETY:` comment.
- **API design**: derive common traits (`Debug`, `Clone`, `PartialEq`) where they make sense; keep fields private behind constructors.
- **Docs**: `///` on every public item; include an example for non-obvious APIs.
- **Tests**: unit tests in `#[cfg(test)] mod tests` next to the code, integration tests in `tests/`. Run `cargo test`.
