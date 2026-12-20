# Config

Crates: `config` (config-rs) with `default-features = false` and `yaml`, `toml`, `json`; `etcetera` for the default location. `config` parses all three formats itself, so no separate parser is needed. Checked against `config` 0.15 and `etcetera` 0.11.

When the application warrants configuration, the config file belongs to the user. The application reads it and does not embed or require one; defaults live in the settings types.

## Location

The first of:

1. `--config <FILE>`
2. `MYAPP_CONFIG`
3. `config.yaml`, `config.toml` or `config.json` in `$XDG_CONFIG_HOME/myapp/`, which defaults to `~/.config/myapp/`, on macOS too

A file the user names has to exist. The default one is optional.

Development scripts and tasks keep their files in `./.myapp/` by setting `MYAPP_CONFIG=./.myapp/config.yaml`, so a development run leaves the user's real config alone. Add `/.myapp/` to `.gitignore`.

Commit a `config.example.yaml` showing the settings people are likely to change, with their defaults. A test that loads it keeps it from going stale.

## Loader

```rust
use std::collections::HashMap;
use std::path::{Path, PathBuf};

use config::{Config, ConfigError, Environment, File};
use serde::Deserialize;

use crate::cli::Cli;
use crate::logging::Logging;

#[derive(Debug, Default, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct MyappSettings {
    pub logging: Logging,
    pub server: Server,
}

#[derive(Debug, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct Server {
    pub host: String,
    pub port: u16,
}

impl Default for Server {
    fn default() -> Self {
        Self {
            host: "127.0.0.1".into(),
            port: 8080,
        }
    }
}

impl MyappSettings {
    pub fn load(
        cli: &Cli,
        default_dir: &Path,
        mut variables: HashMap<String, String>,
    ) -> Result<Self, ConfigError> {
        variables.remove("MYAPP_CONFIG");

        let path = cli.config.clone().or_else(|| default_file(default_dir));
        let file: Vec<_> = path.map(File::from).into_iter().collect();
        Config::builder()
            .add_source(file)
            .add_source(
                Environment::with_prefix("MYAPP")
                    .prefix_separator("_")
                    .separator("__")
                    .source(Some(variables)),
            )
            .set_override_option("logging.level", cli.logging.level())?
            .set_override_option("logging.format", cli.logging.format())?
            .set_override_option("server.port", cli.server_port)?
            .build()?
            .try_deserialize()
    }
}

fn default_file(dir: &Path) -> Option<PathBuf> {
    ["config.yaml", "config.toml", "config.json"]
        .map(|name| dir.join(name))
        .into_iter()
        .find(|path| path.exists())
}
```

The loaded settings become part of the context built up front; see [layout.md](layout.md).

Each struct's `Default` supplies its defaults, so a config file only needs the settings the user wants to change. For a required setting, remove the struct-level `default` from its struct and from `MyappSettings`, and put `#[serde(default)]` on the fields that still have one; loading then fails and names the missing field.

## Showing the result

With this many layers, people will ask which value won. A `myapp config show` command that prints the context with `println!("{ctx:#?}")` answers that, and `SecretString` fields print as redacted. A password inside an ordinary `String`, such as a database URL, does not, so make that field a `SecretString` too.

## Pitfalls

- **Set `prefix_separator("_")` explicitly.** It otherwise copies `separator`, so the app reads `MYAPP__PORT` and silently ignores `MYAPP_PORT`.
- **Put `deny_unknown_fields` on settings structs.** It turns `MYAPP_SERVER_PORT`, with one `_` too few, into an error instead of an ignored variable.
- **Remove `MYAPP_` variables that are not settings**, such as `MYAPP_CONFIG`, before adding the env source. `deny_unknown_fields` rejects them otherwise.
- **Use `snake_case` keys in every format.** Env names are lowercased, so they never match a `camelCase` key.
- **Leave `try_parsing` off.** Numbers and booleans already convert to the field's type. Turning it on rewrites strings that look numeric: a token of `00123` becomes `123`.
- **Keep lists in the config file.** An env var holding `a,b` does not load into a `Vec`. If a list must come from env, use `.try_parsing(true).list_separator(",").with_list_parse_key("tags")`; without the key, every string setting is split into a list. This accepts the `try_parsing` problem above.
- **Look for the default file before adding it**, as `default_file` does. `File::required(false)` also hides a file that exists but cannot be read, so the app starts with defaults instead of the user's settings.
- **Keep one config file in the default directory.** When several formats are present, only the first is loaded, with no warning.
- **Use `etcetera::choose_base_strategy`.** `dirs::config_dir()` returns `~/Library/Application Support` on macOS.
