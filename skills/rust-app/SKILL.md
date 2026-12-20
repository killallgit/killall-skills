---
name: rust-app
description: House defaults for Rust applications - project layout, dependency injection, clap arguments, config files, env vars, .env and secrets, logging, errors, tests, and clean shutdown. Use when starting a Rust project, or when adding or changing any of these in an existing one.
user-invocable: false
---

# Rust applications

These are defaults, not rules. Take the parts that fit, and adapt them when the project has a reason to differ.

## Existing projects

Never rewrite an existing project to match these files. Each topic stands alone, so adopt them one at a time and only when the user wants them.

1. **Audit before changing.** Compare the project with each topic and list the differences, one line each, marked as self-contained (toolchain file, lints, error types) or visible to users (config files, env var names, flags, output, and logging when it would change a log format something else reads). Judge each by its actual impact. Change nothing yet.
2. **The user picks.** Offer the list and let them choose which differences to close, or none. A difference is not a defect: the project may differ for a reason, and a topic that does not apply is skipped without comment. Check before skipping: a CLI that runs a long-lived worker or watcher still needs `services.md`.
3. **Keep names users depend on.** Existing flags, env vars, config paths, exit codes and public types stay. Add the new name beside the old and keep the old working; remove it only when the user says so.
4. **One topic per change.** Each adopted topic is its own commit or PR, so it can be reviewed or reverted alone.
5. **When the task touches a topic, follow what is there.** Adding a flag to a project with its own flag conventions uses those conventions, not the ones here.

## One setting, three names

`myapp` / `MYAPP` stand for the application's name. A setting has the same path everywhere:

| Config file | Env var | Flag |
| --- | --- | --- |
| `logging.level` | `MYAPP_LOGGING__LEVEL` | `--logging.level` |
| `something.child_something` | `MYAPP_SOMETHING__CHILD_SOMETHING` | `--something.child_something` |

In env vars, `__` means the next name is a child field in the YAML. A single `_` is part of a name.

Later layers win: defaults in code, the user's config file, `.env`, env vars, flags.

Use dependency injection: code receives its configuration and collaborators instead of finding them. Usually that means gathering the configuration up front into an object such as `MyappCtx` or `MyappConfig` and passing it in, layered where that helps.

## Topics

Read only the files the task needs. Each has the crates to use, the conventions, example code to adapt, and known pitfalls.

| Topic | File |
| --- | --- |
| Starting a project, module layout, dependency injection and context objects, `main.rs`, splitting into a workspace | [references/layout.md](references/layout.md) |
| Flags, subcommands, the usual `--config` and `-v`, `--json` output | [references/arguments.md](references/arguments.md) |
| Config file location and formats, the settings loader, `config show` | [references/config.md](references/config.md) |
| Env var loading, `.env`, secrets, external names such as `STRIPE_API_KEY` | [references/env-and-secrets.md](references/env-and-secrets.md) |
| Log levels, formats and files | [references/logging.md](references/logging.md) |
| Error types, `thiserror` and `anyhow`, reporting and exit codes | [references/errors.md](references/errors.md) |
| Unit and integration tests, fakes, tests that need a network | [references/testing.md](references/testing.md) |
| Servers, workers and watchers: shutdown, timeouts, health checks | [references/services.md](references/services.md) |

Add crates with `cargo add` so versions are current.

Before finishing, run `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings` and `cargo test`. If settings changed, run the app and confirm the intended layer wins.
