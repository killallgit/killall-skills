# Layout

Crates: `anyhow` in the binary and `thiserror` in the library, as described in [errors.md](errors.md), and `tokio` with only the features used when the app does concurrent IO.

Start with one package holding a library and a thin binary. Leave out the modules the application does not need.

```text
src/
  main.rs        load .env, parse arguments, build the context, start logging, inject adapters, run
  lib.rs
  cli.rs         clap types
  context.rs     MyappCtx: configuration gathered for injection
  settings.rs    settings types, defaults and loader
  secrets.rs     secrets that keep their external names
  logging.rs     logging settings and setup
  core/          domain types and decisions, no IO
  <adapter>/     one module per outside system: database, HTTP API, filesystem
```

- Dependencies point inward: adapters and `main` use `core`; `core` uses neither. Where `core` needs an outside system, it defines the trait and the adapter implements it.
- Read the process environment and exit in `main.rs`. Everything else takes what it needs as arguments, which keeps tests free of global state.

## Dependency injection

The principle is dependency injection: code receives its configuration and collaborators instead of finding or building them itself. How to arrange that is case by case.

A good starting point is to gather the configuration up front, defaults included, into one object and inject it. Values are then known and validated before work starts, and code further down has no need to read a file or env var or fill in a default.

Name the object for the application or domain plus `Ctx`, `Config`, `Cfg` or `Settings`, such as `TabsCtx` or `TabsConfig`. A small application may need only its settings object. A larger one can layer them: an application context at the top, and narrower ones such as `TabsCtx` built from it for each domain. This example is a top-level context holding settings and secrets:

```rust
use std::collections::HashMap;
use std::path::Path;

use config::ConfigError;

use crate::cli::Cli;
use crate::secrets::Secrets;
use crate::settings::MyappSettings;

/// Everything the application is configured with, complete before any work starts.
#[derive(Debug)]
pub struct MyappCtx {
    pub settings: MyappSettings,
    pub secrets: Secrets,
}

impl MyappCtx {
    pub fn load(
        cli: &Cli,
        default_dir: &Path,
        variables: HashMap<String, String>,
    ) -> Result<Self, ConfigError> {
        Ok(Self {
            settings: MyappSettings::load(cli, default_dir, variables.clone())?,
            secrets: Secrets::load(variables)?,
        })
    }
}
```

- Build each context where its layer is assembled, starting in `main.rs`, and treat it as read-only afterwards.
- Pass a component the narrowest thing that serves it: a context, one section such as `&ctx.settings.server`, or a single value.
- Inject collaborators the same way: build the adapter from the context and hand it to `core` through the trait, so tests can pass a fake; see [testing.md](testing.md).

## `main.rs`

```rust
use std::collections::HashMap;
use std::ffi::OsStr;
use std::process::ExitCode;

use anyhow::{Context, bail};
use clap::Parser;
use etcetera::BaseStrategy;
use myapp::{cli::Cli, context::MyappCtx, logging};

fn main() -> ExitCode {
    match load_dotenv().and_then(|()| run(Cli::parse())) {
        Ok(()) => ExitCode::SUCCESS,
        Err(error) => {
            eprintln!("Error: {error:#}");
            ExitCode::FAILURE
        }
    }
}

/// The parse error is replaced because it quotes the bad line, which may hold a secret.
fn load_dotenv() -> anyhow::Result<()> {
    match dotenvy::dotenv() {
        Ok(_) => Ok(()),
        Err(error) if error.not_found() => Ok(()),
        Err(dotenvy::Error::LineParse(..)) => {
            bail!(".env has an invalid line; put values with spaces or symbols in single quotes")
        }
        Err(error) => Err(error).context("could not load .env"),
    }
}

#[tokio::main]
async fn run(cli: Cli) -> anyhow::Result<()> {
    let config_dir = etcetera::choose_base_strategy()?.config_dir().join("myapp");
    let ctx = MyappCtx::load(&cli, &config_dir, variables())
        .context("could not load the configuration")?;
    logging::init(&ctx.settings.logging).context("could not start logging")?;

    // build the adapters from ctx and inject them into core
    Ok(())
}

/// `std::env::vars` panics on any value that is not Unicode, even an unrelated one.
fn variables() -> HashMap<String, String> {
    std::env::vars_os()
        .map(|(name, value)| (lossy(&name), lossy(&value)))
        .collect()
}

fn lossy(text: &OsStr) -> String {
    text.to_string_lossy().into_owned()
}
```

`.env` loads in a plain `fn main`, before the async runtime starts, because it changes the process environment and that is unsafe once other threads run.

## Project settings

- Latest stable edition, `Cargo.lock` committed, and `rust-toolchain.toml` with `channel = "stable"` and the `rustfmt` and `clippy` components.
- Lints: `unsafe_code = "forbid"` under `rust`, and `all = { level = "warn", priority = -1 }` under `clippy`.

## Workspace

Split when a part needs to be shared by two binaries, published, or kept from depending on something.

- Put members in `crates/<name>`, with package names `myapp-<name>`: `core`, one per adapter, and `cli` for the binary.
- Declare shared versions once in `[workspace.dependencies]` and use `name.workspace = true` in members.
- Share `edition` and lints through `[workspace.package]` and `[workspace.lints]`. Each member opts in with `edition.workspace = true` and `[lints] workspace = true`.
- Add `--workspace` to the clippy and test commands.
