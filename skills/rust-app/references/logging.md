# Logging

Crates: `tracing`, `tracing-subscriber` with `json`, and `tracing-appender` for log files. Checked against `tracing-subscriber` 0.3 and `tracing-appender` 0.2.

| Setting | Values | Default |
| --- | --- | --- |
| `logging.level` | `error`, `warn`, `info`, `debug`, `trace` | `info` |
| `logging.format` | `text`, `json`, `fancy` (multi-line, for reading during development) | `text` |
| `logging.dir` | Directory for daily log files, written as well as stderr | unset: stderr only |

- A simple application can support only `text`: delete `Format`, the `format` field, the format flags and the `json` feature, and have `output` return `layer.boxed()`.
- Logs go to stderr. Stdout is for the program's output, so it can be piped.
- `level` applies to the application's own crates. Dependencies log at `warn` and above, or only `error` when `level` is `error`.
- Record values as fields, `info!(port, "started")`, so `json` output can be queried.

```rust
use std::io::IsTerminal;
use std::path::PathBuf;

use clap::ValueEnum;
use serde::Deserialize;
use tracing_appender::rolling::{InitError, RollingFileAppender, Rotation};
use tracing_subscriber::filter::{LevelFilter, Targets};
use tracing_subscriber::fmt::MakeWriter;
use tracing_subscriber::prelude::*;
use tracing_subscriber::{Layer, Registry, fmt};

#[derive(Debug, Default, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct Logging {
    pub level: Level,
    pub format: Format,
    pub dir: Option<PathBuf>,
}

#[derive(Debug, Default, Clone, Copy, Deserialize, ValueEnum)]
#[serde(rename_all = "lowercase")]
pub enum Level {
    Error,
    Warn,
    #[default]
    Info,
    Debug,
    Trace,
}

#[derive(Debug, Default, Clone, Copy, Deserialize, ValueEnum)]
#[serde(rename_all = "lowercase")]
pub enum Format {
    #[default]
    Text,
    Json,
    Fancy,
}

impl From<Level> for LevelFilter {
    fn from(level: Level) -> Self {
        match level {
            Level::Error => Self::ERROR,
            Level::Warn => Self::WARN,
            Level::Info => Self::INFO,
            Level::Debug => Self::DEBUG,
            Level::Trace => Self::TRACE,
        }
    }
}

pub fn init(logging: &Logging) -> Result<(), InitError> {
    let level = LevelFilter::from(logging.level);
    let filter = Targets::new()
        .with_default(level.min(LevelFilter::WARN))
        .with_target("myapp", level);

    let ansi = std::io::stderr().is_terminal();
    let mut outputs = vec![output(logging.format, std::io::stderr, ansi)];
    if let Some(dir) = &logging.dir {
        let file = RollingFileAppender::builder()
            .rotation(Rotation::DAILY)
            .filename_prefix("myapp")
            .filename_suffix("log")
            .build(dir)?;
        outputs.push(output(logging.format, file, false));
    }

    tracing_subscriber::registry()
        .with(outputs)
        .with(filter)
        .init();
    Ok(())
}

fn output<W>(format: Format, writer: W, ansi: bool) -> Box<dyn Layer<Registry> + Send + Sync>
where
    W: for<'a> MakeWriter<'a> + Send + Sync + 'static,
{
    let layer = fmt::layer().with_writer(writer).with_ansi(ansi);
    match format {
        Format::Text => layer.boxed(),
        Format::Json => layer.json().boxed(),
        Format::Fancy => layer.pretty().boxed(),
    }
}
```

## Pitfalls

- **Start logging straight after loading settings.** Errors before that go to stderr with `eprintln!`.
- **Use underscores in `with_target`.** It matches by prefix on the crate name, so `"myapp"` also covers `myapp_core`; for a package named `my-app`, use `"my_app"`.
- **Keep `level` an enum.** With `EnvFilter`, a misspelled level such as `inof` is read as a module name and turns off every log without an error.
- **Write values in lowercase.** `INFO` is rejected.
