# Enum & Constant Dictionary

This document aggregates system constants, CLI exit codes, and key configuration options defined within the `migasfree-client` codebase.

---

## 1. System Exit Codes

| Constant / Code | Numeric Value | Meaning | Description |
| :--- | :--- | :--- | :--- |
| `ALL_OK` | `0` | Success | Command completed successfully with no errors. |
| `EPERM` | `1` | Operation not permitted | Critical permission, cryptographic validation failure, or lock file busy (another instance running). |
| `ENOENT` | `2` | No such file or directory | Missing necessary directories, config file, or script paths. |
| `EAGAIN` | `11` | Resource temporarily unavailable | Server saturation; retry required. |
| `EACCES` | `13` | Permission denied | Non-root execution of privileged commands, local file-write failures, or logging issues. |
| `ENOTDIR` | `20` | Not a directory | Target path expected to be a directory is not one. |
| `EINVAL` | `22` | Invalid argument | Invalid configuration or CLI parameter value. |
| `ENODATA` | `61` | No data available | Missing server metadata, invalid computer ID, or missing registration information. |
| `EPROTO` | `71` | Protocol error | Package Management System (PMS) transaction failed or returned an error status. |
| `EBADMSG` | `74` | Bad message | Invalid/malformed cryptographic envelope (`safe=True`) or JSON response. |
| `ECONNREFUSED` | `111` | Connection refused | Server refused connection. |
| `EINPROGRESS` | `115` | Operation in progress | Interrupted by user signal (SIGINT, SIGTERM, SIGQUIT). Exit gracefully. |

---

## 2. Configuration Settings (`migasfree.conf`)

Located at `/etc/migasfree.conf` on Linux and `%PROGRAMDATA%\migasfree-client\migasfree.conf` on Windows.

### `[client]` Section

| Parameter Name | Data Type | Default Value | Description |
| :--- | :--- | :--- | :--- |
| `Server` | `String` | `https://localhost` | Full URL (scheme, host, port) of the Migasfree Server (defaults to `https://` when scheme omitted). |
| `Project` | `String` | Automatically discovered | Name of the deployment project. Used for package channels. |
| `Auto_Update_Packages` | `Boolean` | `True` | Determines whether the client automatically runs upgrades for mandatory packages. |
| `Manage_Devices` | `Boolean` | `True` | If `True`, enables automatic CUPS/Windows printer installation and matching. |
| `Upload_Hardware` | `Boolean` | `True` | Controls whether local hardware profiles are uploaded to the server inventory. |
| `Computer_Name` | `String` | Hostname | Override name used to identify this computer on the server. |
| `Debug` | `Boolean` | `False` | Toggles detailed debug logs in `/var/log/migasfree.log` or `%PROGRAMDATA%\migasfree-client\migasfree.log`. |
| `Verify_Hostname` | `Boolean` | `True` | Controls TLS server hostname verification. |
| `Proxy` | `String` | `None` | Network HTTP/HTTPS proxy to route API requests. |
| `Package_Proxy_Cache` | `String` | `None` | Proxy caching server address for package file downloads. |

### `[packager]` Section

| Parameter Name | Data Type | Default Value | Description |
| :--- | :--- | :--- | :--- |
| `User` | `String` | `None` | Username of authorized package manager for file uploads. |
| `Password` | `String` | `None` | Password of package manager. |
| `Project` | `String` | `None` | Targeted repository project. |
| `Store` | `String` | `None` | Server-side directory to upload files to. |

---

## 3. CLI Subcommand Arguments & Mutual Exclusions

### Subcommand: `sync`

- `--force-upgrade` / `-f`: Forces package updates. Sets `auto_update_packages` to true in memory.
- `--json` / `-j`: Streams structured JSON output.
- Mutually exclusive synchronization filters (Only one allowed):
  - `--devices` / `-dev`: Run ONLY device (printer) synchronization.
  - `--hardware` / `-hard`: Run ONLY hardware inventory collection and upload.
  - `--software` / `-soft`: Run ONLY software inventory upload.
  - `--attributes` / `-att`: Run ONLY attribute evaluation and upload.
  - `--faults` / `-fau`: Run ONLY fault evaluation and upload.

### Subcommand: `tags`

- Mutually exclusive operations (Exactly one required):
  - `--get` / `-g`: Output currently assigned tags in JSON format.
  - `--set` / `-s`: Specify new tags to set in server.
  - `--communicate` / `-c`: Commits/reports tags to server.

### Subcommand: `register`

- Mutually exclusive password options (Optional):
  - `--password` / `-p`: Password string.
  - `--password-stdin`: Read password from `stdin`.

### Subcommand: `upload`

- Mutually exclusive targets (Exactly one required):
  - `--file` / `-f`: Specific path of file/package to upload.
  - `--dir` / `-r`: Directory containing files/packages to upload.
- Mutually exclusive password options (Optional):
  - `--password` / `-p`: Password string.
  - `--password-stdin`: Read password from `stdin`.

### Subcommand: `packages`

- Mutually exclusive queries (Exactly one required):
  - `--available` / `-a`: List available packages in configured repositories.
  - `--installed` / `-i`: List locally installed packages.

### Subcommand: `user-check`

- Mutually exclusive password options (Optional):
  - `--password` / `-p`: Password string.
  - `--password-stdin`: Read password from `stdin`.

### Subcommand: `devices`

- Mutually exclusive actions (Optional; defaults to assigned devices):
  - `--available` / `-a`, `--logical` / `-l`, `--capabilities` / `-c`, `--assign`, `--unassign`, `--set-default`.
