# Env vars, `.env` and secrets

Crates: `dotenvy` for `.env`, `secrecy` with `serde` for secret values. Checked against `dotenvy` 0.15 and `secrecy` 0.10.

A new field in the settings struct gets its `MYAPP_` variable with no extra code; the loader is in [config.md](config.md).

## `.env`

Load `.env` at startup, before parsing arguments, so it can supply anything an env var can, including `MYAPP_CONFIG`. The file is optional, and real env vars win over it. `load_dotenv` is in [layout.md](layout.md).

It usually holds config overrides, which line up with the config file, and secrets.

Keep `.env` out of git with `.gitignore`, and commit a `.env.example` that lists the variables with a short comment and no real values. Update it when a variable is added or renamed.

## External names and secrets

A variable that already has a common name, such as `STRIPE_API_KEY`, generally keeps it. Sometimes there is a reason to put our name on it, for example when the application needs a different key from the one other tools on the machine use. Decide case by case:

- **Keeps its external name**: read it into a `Secrets` struct, as below.
- **Takes our name**: make it an ordinary settings field. `stripe.api_key` is `MYAPP_STRIPE__API_KEY`.

Either way, give a secret the type `SecretString`, which keeps it out of debug output and logs.

```rust
use std::collections::HashMap;

use config::{Config, ConfigError, Environment};
use secrecy::SecretString;
use serde::Deserialize;

/// Each field is read from the variable of the same name in capitals: `STRIPE_API_KEY`.
#[derive(Debug, Deserialize)]
pub struct Secrets {
    pub stripe_api_key: SecretString,
    pub sentry_dsn: Option<SecretString>,
}

impl Secrets {
    pub fn load(variables: HashMap<String, String>) -> Result<Self, ConfigError> {
        Config::builder()
            .add_source(Environment::default().source(Some(variables)))
            .build()?
            .try_deserialize()
    }
}
```

A missing required secret fails by name. Use `Option` for one that only some commands need.

## Pitfalls

- **Single-quote `.env` values containing spaces, `$` or other symbols.** Unquoted, `ab$A` has `$A` replaced by the variable `A`, so a secret changes without an error.
- **Replace dotenvy's parse error.** It quotes the bad line, which may hold a secret.
- **`.env` is searched for in parent directories too**, while a relative `MYAPP_CONFIG` inside it resolves from the current directory.
