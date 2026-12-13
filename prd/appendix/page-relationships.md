# Command Flow & State Transitions

This document maps out the high-level operational lifecycle, dependency graph, and state transitions of `migasfree-client` sessions.

---

## 1. High-Level Lifecycle & Dependency Graph

`migasfree-client` execution follows a structured, sequential security and configuration validation flow. It verifies identities and states before initiating active workloads.

```mermaid
graph TD
    Start([Execute migasfree CLI]) --> ParseArgs[Parse Arguments & Dispatch Subcommand]
    ParseArgs --> CmdInit[Load Config & Logging in MigasFreeCommand]
    CmdInit --> PrivCheck{Command Requires Root / Keys?}

    PrivCheck -- Root missing on privileged cmd --> FailPrivs[Exit with EACCES]
    PrivCheck -- Keys missing on signed cmd --> AutoReg{Auto-Register Configured?}
    AutoReg -- Success --> SyncCheck
    AutoReg -- Failure --> FailKeys[Exit with EPERM]
    PrivCheck -- OK / Public --> SyncCheck{Full sync & agent active?}

    SyncCheck -- Yes --> CheckSaturate{Is Server Saturated?}
    CheckSaturate -- Yes --> Saturated[Exit with EAGAIN]
    CheckSaturate -- No --> ExecCmd[Execute Subcommand Action]
    SyncCheck -- No --> ExecCmd

    ExecCmd --> Finish([Exit with ALL_OK])
```

---

## 2. Cross-Command State Coupling

CLI commands do not run in a continuous UI state machine but share persistent files and database configurations that couple their behaviors.

| Origin Command | Destination Command | Shared Resource | Shared State / Description |
| :--- | :--- | :--- | :--- |
| `register` | `sync` | Cryptographic Keys & Certificates | `register` downloads the asymmetric keys (`server.pub` and `<project>.pri`) and mTLS certificate. If keys are missing, `sync` attempts auto-registration first and exits with `EPERM` only if keys remain absent or unreadable. |
| `sync` | `traits` | `computer_traits.json` | `sync` persists the retrieved `before`/`after` trait snapshots in `computer_traits.json` under `/var/migasfree-client/` (or `%PROGRAMDATA%\migasfree-client\`). `migasfree traits` queries the server read-only without modifying `computer_traits.json`. |
| `sync` | Event Hooks | `.json` & `.env` | `sync` calculates the diff between `before` and `after` traits to select matching `events.d/<key>/` hook directories, and writes the full `before`/`after` state (`BEFORE_TRAIT_*` and `TRAIT_*`, quoted with `shlex.quote`) into `events.d/.env` and `events.d/.json` before running scripts. |
| `conf` | All Commands | `migasfree.conf` | Modifying settings (such as proxy, cache, or update flags) via the `conf` command immediately alters the communication and package updates of subsequent runs of `sync`, `register`, or `upload`. |
| `register` | `info` | Keys & Server Identity | `info` uses the registered keys and mTLS certificates to query `get_computer_id()` and `get_info()` from the server on each invocation (`_computer_id` is held in memory per run). |
