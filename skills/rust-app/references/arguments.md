# Arguments

Crate: `clap` with `derive` and `env`. Checked against 4.6.

These flags are usually there by default:

| Flag | Meaning |
| --- | --- |
| `--config <FILE>` | Config file to use |
| `--verbose`, `-v` | `--logging.level debug` |
| `--text`, `--fancy` | `--logging.format` with that value |
| `--json` | Print the command's result to stdout as JSON |

`-v`, `--text` and `--fancy` are shorthands. Each sets the same setting as its long form, so it also overrides env vars and the config file. Include the format shorthands for the formats the application supports.

- `--json` is about output, not logging, and leaves the log format alone; JSON logs are `--logging.format json`. Logs go to stderr, so stdout stays parseable. Include it when the application has a result worth reading from a script.
- Use a `Subcommand` enum once there is more than one action. `global = true` lets shared flags work after the subcommand too.
- Add a flag for a setting when people change it from run to run.
- Make a setting's flag an `Option<T>` with no clap default and no `env`; those come from the other layers, so each is defined once. Clap's `env` is for values needed before config loads, such as `--config`.

```rust
use std::path::PathBuf;

use clap::{Args, Parser, ValueEnum};

use crate::logging::{Format, Level};

#[derive(Debug, Parser)]
#[command(version, about)]
pub struct Cli {
    /// Config file [default: ~/.config/myapp/config.{yaml,toml,json}]
    #[arg(long, global = true, value_name = "FILE", env = "MYAPP_CONFIG")]
    pub config: Option<PathBuf>,

    /// Print the result as JSON
    #[arg(long, global = true)]
    pub json: bool,

    /// Port to listen on
    #[arg(long = "server.port", value_name = "PORT")]
    pub server_port: Option<u16>,

    #[command(flatten)]
    pub logging: LoggingArgs,
}

#[derive(Debug, Args)]
pub struct LoggingArgs {
    /// Log level
    #[arg(long = "logging.level", global = true, value_name = "LEVEL")]
    level: Option<Level>,

    /// Same as --logging.level debug
    #[arg(long, short, global = true, conflicts_with = "level")]
    verbose: bool,

    /// Log format
    #[arg(long = "logging.format", global = true, value_name = "FORMAT")]
    format: Option<Format>,

    /// Same as --logging.format text
    #[arg(long, global = true, conflicts_with_all = ["format", "fancy"])]
    text: bool,

    /// Same as --logging.format fancy
    #[arg(long, global = true, conflicts_with = "format")]
    fancy: bool,
}

impl LoggingArgs {
    pub fn level(&self) -> Option<String> {
        let shorthand = self.verbose.then_some(Level::Debug);
        shorthand.or(self.level).map(name)
    }

    pub fn format(&self) -> Option<String> {
        let shorthand = match (self.text, self.fancy) {
            (true, _) => Some(Format::Text),
            (_, true) => Some(Format::Fancy),
            _ => None,
        };
        shorthand.or(self.format).map(name)
    }
}

fn name(value: impl ValueEnum) -> String {
    let value = value.to_possible_value().expect("no variant is skipped");
    value.get_name().to_owned()
}
```

The loader in [config.md](config.md) applies these with `set_override_option`.
