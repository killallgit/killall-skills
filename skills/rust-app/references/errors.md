# Errors

Crates: `thiserror` for error types in the library, `anyhow` in the binary. Checked against `thiserror` 2 and `anyhow` 1.

- The library returns typed errors, so callers and tests can match on what went wrong. `anyhow` stays in `main.rs` and the rest of the binary, where errors are only reported.
- Give a module its own error type when its failures differ from its neighbours'. One enum for the whole application tells callers little.
- Name what was being worked on: the file, URL or ID. Below, `path` is in the message because `io::Error` does not include it.
- Let errors travel up with `?`. Print or log each one once, where it is handled. For most that is `main`, which also picks the exit code; clap uses 2 for wrong arguments.
- Keep `unwrap` for tests. Use `expect` for what cannot happen, and say why it cannot.

```rust
use std::io;
use std::path::{Path, PathBuf};

use thiserror::Error;

#[derive(Debug, Error)]
pub enum ImportError {
    #[error("could not read {path}")]
    Read { path: PathBuf, source: io::Error },
    #[error("{path} has no orders")]
    Empty { path: PathBuf },
}

pub fn read_orders(path: &Path) -> Result<Vec<String>, ImportError> {
    let text = std::fs::read_to_string(path).map_err(|source| ImportError::Read {
        path: path.to_owned(),
        source,
    })?;
    let orders: Vec<String> = text.lines().map(str::to_owned).collect();
    if orders.is_empty() {
        return Err(ImportError::Empty {
            path: path.to_owned(),
        });
    }
    Ok(orders)
}
```

In the binary, add the step that failed with `.context("could not start logging")?` when the error does not already say it. `main` in [layout.md](layout.md) prints the result.

## Pitfalls

- **Print with `{error:#}`.** Plain `{error}` shows only the outermost message and drops the causes.
- **Leave the cause out of the message when it is a `source` or `#[from]` field.** `{error:#}` already prints the chain, so `"could not read {path}: {source}"` shows the cause twice.
- **Keep secrets out of messages.** An error can quote its input, such as a URL with a token in it.
