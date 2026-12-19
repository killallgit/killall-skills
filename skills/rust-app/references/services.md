# Long-running applications

For servers, workers and watchers. Crates: `tokio` with `signal`, `time` and `macros`. Checked against 1.x.

- **Stop cleanly on Ctrl-C and SIGTERM**, which is what service managers and containers send. Stop taking new work, finish or cancel what is running, then return from `run`, so buffers are flushed and `main` picks the exit code.
- **Limit how long stopping takes.** Wrap it in `tokio::time::timeout` with a limit shorter than the platform's; Docker kills the process after 10 seconds by default, Kubernetes after 30.
- **Put a timeout on every call to an outside system**, and make it a setting. Many clients have none by default.
- **Give a server a health endpoint.** A liveness check answers whether the process itself works. Leave outside systems to a separate readiness check, or an outage elsewhere gets the application restarted.

```rust
use std::io;

use tokio::signal::ctrl_c;
use tokio::signal::unix::{SignalKind, signal};

/// Completes when the process is asked to stop. Unix only.
pub async fn stop_requested() -> io::Result<()> {
    let mut terminate = signal(SignalKind::terminate())?;
    tokio::select! {
        result = ctrl_c() => result,
        _ = terminate.recv() => Ok(()),
    }
}
```

Call it from the binary and inject the result: the server takes a future or a `CancellationToken` (from `tokio-util`), so a test can stop it without a signal.
