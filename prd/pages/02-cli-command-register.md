# CLI Command: register & identity

> **Namespace:** `migasfree register`, `migasfree import-mtls`, `migasfree remove-keys`
> **Access Privilege:** **Root / Administrator**
> **Scope:** Multi-platform (Linux & Windows)

---

## 1. Overview

The registration process is the initial onboarding step for any computer in the Migasfree fleet. It authenticates the machine against the server, enrolls it within a specific project deployment group, downloads asymmetrical cryptographic project keys (`server.pub` and `<project>.pri`), and establishes Mutual TLS (mTLS) certificates for subsequent communication.

---

## 2. CLI Usage Reference

### Register Computer

```bash
migasfree register [options]
```

| Parameter | Type | Required | Default | Description |
| :--- | :--- | :--- | :--- | :--- |
| `-u`, `--user` | `String` | No | `None` | Username authorized to register new machines in the targeted Migasfree project. |
| `-p`, `--password` | `String` | No | `None` | Password for the registration user (prompted interactively if omitted). |
| `--password-stdin` | `Flag` | No | `False` | Read password from standard input (mutually exclusive with `-p`). |
| `-y`, `--assume-yes` | `Flag` | No | `False` | Skip interactive configuration confirmation prompt. |

### Import mTLS Certificates

```bash
migasfree import-mtls <cert_file_path> [options]
```

| Parameter | Type | Required | Default | Description |
| :--- | :--- | :--- | :--- | :--- |
| `cert_file_path` | `String` | Yes | `None` | Tar archive (`.tar`, `.tar.gz`) containing a PKCS#12 (`.p12`) client certificate bundle. |
| `-s`, `--server` | `String` | No | Configured server | Target server URL or hostname to associate the imported certificate with. |

### Remove Local Keys

```bash
migasfree remove-keys [options]
```

| Parameter | Type | Required | Default | Description |
| :--- | :--- | :--- | :--- | :--- |
| `-a`, `--all` | `Flag` | No | `False` | Removes client keys from all known servers (`KEYS_PATH`) instead of only the active one (does not alter `migasfree.conf` or `MTLS_PATH`). |

---

## 3. Detailed Registration Flow

When `migasfree register` is run, it performs the following sequential actions:

```mermaid
graph TD
    Start([Execute migasfree register]) --> PromptOptions{Confirm Local Settings?}
    PromptOptions -- No --> ShowError[Show config error & Exit EAGAIN]
    PromptOptions -- Yes --> CheckAuto{Auto-Registration Enabled?}
    
    CheckAuto -- Yes --> AutoReg[Post project, platform, PMS & arch to get_project_keys]
    CheckAuto -- No --> ManualPrompt[Prompt for admin Username & Password]
    
    ManualPrompt --> PostCredentials[Post credentials, project, platform, PMS & arch to get_project_keys]
    AutoReg --> HandleKeysResponse
    PostCredentials --> HandleKeysResponse{Keys Obtained Successfully?}
    
    HandleKeysResponse -- No --> RegFailed[Show error & Exit EPERM/EBADMSG/code]
    HandleKeysResponse -- Yes --> SaveKeys[Write server.pub & <project>.pri to KEYS_PATH]
    
    SaveKeys --> SaveComp[Post hardware UUID, name & network to upload_computer]
    SaveComp --> FetchMtls[Fetch mTLS token, CA cert & P12 cert bundle]
    FetchMtls --> Finish([Show 'Computer registered at server' & Exit ALL_OK])
```

### Verification Actions & Logic

1. **Settings Confirmation**: Before continuing, the client prompts the user for confirmation: `"Have you checked config options in this machine?"`. If answered no, the client instructs the user to configure settings and exits with `EAGAIN`.
2. **TTY redirection**: On Linux, when username or password is missing (`(not user or not pwd) and utils.is_linux()`), the CLI redirects `stdin` to `/dev/tty` so interactive prompts can capture input even under piped execution.
3. **Key Retrieval**: Posts a request to `/api/v1/public/keys/project/` with platform specifications, PMS backend, system architecture, and registration credentials.
4. **Key mapping**: The server's asymmetrical keys are converted locally:
   - `migasfree-server.pub` is mapped to `server.pub`.
   - `migasfree-client.pri` / `migasfree-packager.pri` is mapped to `<project>.pri`.
   These keys are written to `/var/migasfree-client/keys` (Linux) or `%PROGRAMDATA%\migasfree-client\keys` (Windows).
5. **Computer Enrolment**: Posts the computer's motherboard UUID, name, and IP address to `/api/v1/safe/computers/`.
6. **Certificate setup**: Retrieves client certificates for Mutual TLS (mTLS), writing them to `MTLS_PATH` for use in subsequent "safe" API endpoints.

---

## 4. Manual Identity Import (`import-mtls`)

For networks where auto-registration is disabled for security reasons, administrators can manually configure system certificates using `import-mtls`.

- **Input format**: Takes an uncompressed or compressed `.tar` archive containing a PKCS#12 (`.p12`) client certificate bundle.
- **Action**: Validates archive entries (rejecting symlinks, hardlinks, device nodes, and path-traversal attempts), extracts only the regular `.p12` member, converts it to `cert.pem` and `key.pem` under `MTLS_PATH`, and enforces strict `0600` permissions on the private key.

---

## 5. Security & Revocation (`remove-keys`)

If a machine is retired, reassigned, or compromised, administrators can revoke its identity using `remove-keys`.

- **Scope**: By default deletes only the active server's keys directory (`/var/migasfree-client/keys/<server>/` on Linux or `%PROGRAMDATA%\migasfree-client\keys\<server>\` on Windows); passing `-a` / `--all` removes keys for all configured servers.
- **Outcome**: The machine loses its administrative signature and certificate. Subsequent synchronization attempts will fail immediately with `EPERM` until a fresh `register` is executed.
