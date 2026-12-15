---
name: go-style
description: Go coding standards based on Google's Go Style Guide. Use when writing or reviewing Go code.
---

# Go style (Google Go Style Guide)

Source: https://google.github.io/styleguide/go/ — Guide, Decisions, Best Practices.
**Precedence**: the repo's CLAUDE.md and existing code win where they differ (the guide itself values local consistency). Example: if the repo uses testify, keep using it.

## Principles, in priority order
Clarity → Simplicity → Concision → Maintainability → Consistency. Code is written for the reader.

## Formatting
- `gofmt` (or `goimports`) output is mandatory.
- Imports: standard library group first, then others. No dot imports; rename imports only to avoid collisions.

## Naming
- MixedCaps, never underscores. Initialisms keep one case: `URL`, `ID`, `userID`, `ServeHTTP`.
- Package names: short, lowercase, single word. Avoid `util`, `common`, `helper`, `misc`.
- Don't repeat the package in exported names: `widget.New`, not `widget.NewWidget`.
- Getters have no `Get` prefix: `Owner()`, `SetOwner()`.
- Receivers: one or two letters, the same on every method of the type; never `this`/`self`.
- Name length tracks scope: short in small scopes, descriptive in large ones.

## Errors
- Return `error` as the last result; handle it or return it, never drop it silently. `_ =` only with a comment saying why.
- Error strings: lowercase, no trailing punctuation.
- Wrap with context using `%w` at the end: `fmt.Errorf("read config: %w", err)`. Use `%v` when callers should not inspect the cause.
- Check with `errors.Is` / `errors.As`, never string matching.
- Indent the error path, keep the happy path at the left margin; no `else` after a `return`.
- Don't `panic` for ordinary errors.

## Functions, types, and interfaces
- `ctx context.Context` is the first parameter; don't store contexts in structs.
- Define interfaces in the consuming package, only when needed; return concrete types.
- Make the zero value useful. Use `var x T` for zero values.
- Prefer synchronous APIs; when starting goroutines, make their lifetime and exit clear.
- Named results only when they document meaning; no naked returns except in very short functions.

## Comments
- Every exported name has a doc comment: a full sentence starting with the name.
- Comments explain why, not what.

## Tests
- Table-driven tests with `t.Run` subtests where cases share logic.
- Failure messages: `Func(in) = got, want want` — got before want.
- Compare structs with `cmp.Diff` (in repos without an assertion library).
- Prefer `t.Error` to keep going; `t.Fatal` only when the test cannot continue.
- Test helpers call `t.Helper()`.

## Commands
`gofmt -l .`, `go vet ./...`, `go test -race ./...`, plus the repo's linter (e.g. `golangci-lint run`).
