# Testing

Because dependencies are injected, a test passes in what it needs: no env vars, no shared files, no mocking crate by default.

- **Decisions in `core`**: unit tests beside the code, calling it with plain values.
- **Code that uses an outside system**: pass a small fake that implements the trait, as below.
- **Configuration**: build the struct directly, `Server { port: 0, ..Server::default() }`, and pass the narrowest piece the code takes.
- **Settings the application wires up**: pass `MyappSettings::load` a `Cli` from `Cli::parse_from(["myapp", "--server.port", "9000"])`, a temporary directory and a `HashMap` of variables. Set `cli.config = None` after parsing, because clap reads `MYAPP_CONFIG` from the machine running the tests. Test our mapping from flag to setting; the crates test their own parsing and precedence.
- **Public behaviour**: integration tests in `tests/`, which can only use what `lib.rs` exports.

Name a test for what it asserts, and match on the error variant instead of its text.

```rust
use std::future::Future;

pub trait Rates {
    fn rate(&self, currency: &str) -> impl Future<Output = Option<f64>> + Send;
}

pub async fn convert(rates: &impl Rates, amount: f64, currency: &str) -> Option<f64> {
    Some(amount * rates.rate(currency).await?)
}

#[cfg(test)]
mod tests {
    use super::*;

    struct OnlyEuros;

    impl Rates for OnlyEuros {
        async fn rate(&self, currency: &str) -> Option<f64> {
            (currency == "EUR").then_some(2.0)
        }
    }

    #[tokio::test]
    async fn converts_at_the_current_rate() {
        assert_eq!(convert(&OnlyEuros, 10.0, "EUR").await, Some(20.0));
    }

    #[tokio::test]
    async fn an_unknown_currency_has_no_amount() {
        assert_eq!(convert(&OnlyEuros, 10.0, "XXX").await, None);
    }
}
```

## Running them separately

- `cargo test --lib --bins` runs the unit tests, and `cargo test --test '*'` the integration tests.
- Mark tests that are slow or need a network or real service `#[ignore = "needs the rates API"]`. `cargo test` skips them; `cargo test -- --ignored` runs only them.

## Pitfalls

- **Write async methods of a public trait as `-> impl Future<Output = T> + Send`.** `async fn` there triggers the `async_fn_in_trait` warning, and the result cannot be used in `tokio::spawn` from generic code. Implementations can still use `async fn`.
- **Take such a trait as `&impl Rates`.** It does not work as `dyn Rates`. If the implementation has to be chosen at runtime, use an enum of the adapters or the `async-trait` crate.
- **Pass variables in instead of calling `std::env::set_var`.** Tests share one process and run in parallel, so a changed variable leaks into others.
