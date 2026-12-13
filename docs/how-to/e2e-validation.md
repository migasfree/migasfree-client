# End-to-End Field Validation Guide

Automated unit tests (`pytest`) verify internal client logic using isolated temporary paths and mocked system interfaces. Because `migasfree-client` orchestrates real operating system subsystems—PAM and Windows Win32 authentication, kernel file locks, package managers, hardware inventory tools, CUPS/Windows print spoolers, mTLS/JWS/JWE cryptography, and NDJSON IPC streams for `migasfree-play`—every release or major change should pass this end-to-end field validation checklist against a live Migasfree v5 server.

## Validation Workflow

```mermaid
flowchart LR
    P0["0. Lab Prerequisites"] --> P1["1. Local Unprivileged CLI"]
    P1 --> P2["2. Auth & Configuration"]
    P2 --> P3["3. mTLS & Registration"]
    P3 --> P4["4. Signed Read Queries"]
    P4 --> P5["5. Packages & Catalog"]
    P5 --> P6["6. Tags & Devices"]
    P6 --> P7["7. Sync, Hooks & Locks"]
    P7 --> P8["8. Packager Upload"]
    P8 --> P9["9. Multi-PMS Matrix"]
```

---

## 0. Lab Prerequisites

Prepare a disposable **Linux VM/container** (e.g., Ubuntu/Debian, Fedora, openSUSE, Arch, or Alpine) and a disposable **Windows 10/11 VM** (with `wpt` installed), connected to a staging **Migasfree v5 server** (`migasfree-swarm` or development stack).

Ensure the staging server has the following test fixtures configured:

| Server Fixture | Purpose |
| :--- | :--- |
| **Projects** | One matching the Linux distro (e.g., `Ubuntu-24.04`) and one matching Windows (`Windows-10` / `Windows-11`), or explicit `Project` names configured on each client. |
| **Users** | One user with computer registration privileges (`admin`), and one user with packager privileges (`packager`) assigned to a target `Store` (e.g., `org`). |
| **Local OS Accounts** | On each client VM: one administrative account (`admin_local`, member of `sudo`/`wheel` on Linux or `Administrators` on Windows) and one unprivileged standard user (`std_user`). |
| **Properties (Formulas)** | Active client properties in `python` and `bash` (Linux) and `python`, `cmd`, and `powershell` (Windows). |
| **Fault Definitions** | At least one fault check that outputs non-empty text (triggers a fault) and one that outputs nothing (clean). |
| **Server Tags** | At least two selectable server tags (e.g., `TAG-LAB1`, `TAG-LAB2`), one associated with a test deployment. |
| **Deployments & Packages** | An active internal deployment offering a lightweight test package (e.g., `htop` or `tree` on Linux, a small `.tar.gz` package on Windows `wpt`). |
| **App Catalog** | At least one `Category` (note its numeric `<CAT_ID>`) and one `Application` assigned to the project. |
| **Devices (Printers)** | At least one physical `Device` (`<DEV_ID>`) with an associated `Logical` device (`<LOGICAL_ID>`) and `Capability` (`<CAP_ID>`) available to the client's attributes. |

Set shell variables on the test client to simplify copy-pasting commands:

**Linux (`bash`):**

```bash
export MFC_SERVER="migasfree.example.com"
export MFC_PROJECT="Ubuntu-24.04"
export MFC_REG_USER="admin"
export MFC_REG_PASS="admin_secret"
export MFC_PKG_USER="packager"
export MFC_PKG_PASS="packager_secret"
export MFC_STORE="org"
export TEST_PKG="tree"
```

**Windows (`PowerShell` as Administrator):**

```powershell
$env:MFC_SERVER = "migasfree.example.com"
$env:MFC_PROJECT = "Windows-11"
$env:MFC_REG_USER = "admin"
$env:MFC_REG_PASS = "admin_secret"
$env:MFC_PKG_USER = "packager"
$env:MFC_PKG_PASS = "packager_secret"
$env:MFC_STORE = "org"
$TEST_PKG = "7zip"
```

---

## 1. Local Unprivileged Commands (`help`, `version`, `network`, `eval`)

Run these steps **as a standard unprivileged user (`std_user`)** to verify that read-only local commands work without `root`/`Administrator` privileges and do not emit permission errors on log files.

### 1.1 Help and Version

- [ ] **Help output (no arguments):**
  - Linux / Windows: `migasfree` and `migasfree --help`
  - **Expected:** Displays usage and all 22 subcommands; exits with code `0` (`--help` exits in parser without creating log files, while running subcommands such as `migasfree version` or `migasfree network` initializes the user log under `$XDG_RUNTIME_DIR/migasfree-client/migasfree.log` or `/tmp/migasfree-client-<uid>/migasfree.log` with `0600` on Linux, or `%TEMP%\migasfree-client\migasfree.log` on Windows).
- [ ] **Version (human and quiet):**
  - Human: `migasfree version` -> prints version banner and active client configuration table.
  - Quiet: `migasfree -q version` -> prints only the bare version string (e.g., `5.0.0`) on a single line; exit code `0`.

### 1.2 Network Inspection

- [ ] **Human-readable network info:**
  - `migasfree network`
  - **Expected:** Displays `IP Address`, `Netmask`, and `Network` matching the active default-gateway interface.
- [ ] **JSON network info:**
  - `migasfree network --json`
  - **Expected:** Valid single-line JSON object containing keys `"network"`, `"mask"`, and `"ip_address"` (no version banner on `stdout`).

### 1.3 Embedded Python Script Evaluation (`eval`)

This subcommand is critical on Windows where the `cx_Freeze` frozen binary (`migasfree.exe`) acts as its own Python interpreter during `sync`.

- [ ] **Linux:**
  ```bash
  printf 'import sys\nprint("eval-ok", sys.version_info[0])\n' > /tmp/mfc_test_eval.py
  migasfree eval /tmp/mfc_test_eval.py
  rm -f /tmp/mfc_test_eval.py
  ```
- [ ] **Windows (PowerShell):**
  ```powershell
  Set-Content -Path "$env:TEMP\mfc_test_eval.py" -Value "import sys; print('eval-ok', sys.version_info[0]); exit(0)"
  migasfree eval "$env:TEMP\mfc_test_eval.py"
  Remove-Item "$env:TEMP\mfc_test_eval.py"
  ```
- **Expected:** Prints `eval-ok 3` with no version banner, `exit(0)` works cleanly inside frozen binaries, and exit code is `0`.

---

## 2. Local Authentication & Configuration (`user-check`, `conf`)

### 2.1 Local Credential & Privilege Verification (`user-check`)

`migasfree-play` relies on `migasfree -q user-check` to authorize privileged desktop actions.

- [ ] **Administrative user with valid password (human & JSON via `-q`):**
  ```bash
  migasfree user-check -u admin_local -p "<VALID_ADMIN_PASS>"
  migasfree -q user-check -u admin_local -p "<VALID_ADMIN_PASS>"
  ```
  - **Expected:** Human mode shows `[YES] Success` and `[YES] Administrative Access`. Quiet mode (`-q`) outputs valid JSON with `"authenticated": true` and `"is_privileged": true`.
- [ ] **Administrative user with wrong password:**
  ```bash
  migasfree -q user-check -u admin_local -p "wrong_password"
  ```
  - **Expected:** `"authenticated": false`, `"is_privileged": false` (exit code `0`).
- [ ] **Standard unprivileged user with valid password:**
  ```bash
  migasfree -q user-check -u std_user -p "<VALID_STD_PASS>"
  ```
  - **Expected:** `"authenticated": true`, `"is_privileged": false`.
- [ ] **Invalid / flag-like username rejection:**
  ```bash
  migasfree -q user-check -u="-invalid" -p "any"
  ```
  - **Expected:** `"authenticated": false`, `"is_privileged": false` without invoking external shell flags.

### 2.2 Configuration Management (`conf`)

- [ ] **Unprivileged write attempt fails cleanly:**
  - Run as `std_user`: `migasfree conf -s "$MFC_SERVER"`
  - **Expected:** Fails with `EACCES` (`13`) and an insufficient privileges message.
- [ ] **Privileged configuration updates (Linux `sudo` / Windows Administrator):**
  - Linux:
    ```bash
    sudo migasfree conf -s "$MFC_SERVER" -p "$MFC_PROJECT" -a true -m true -u true --verify-hostname true --debug-mode false
    ```
  - Windows:
    ```powershell
    migasfree conf -s $env:MFC_SERVER -p $env:MFC_PROJECT -a true -m true -u true --verify-hostname true --debug-mode false
    ```
  - **Expected:** Updates `/etc/migasfree.conf` (Linux) or `%PROGRAMDATA%\migasfree-client\migasfree.conf` (Windows) preserving existing comments in the file.
- [ ] **Proxy validation and clearing:**
  - Invalid port rejected: `sudo migasfree conf -x "bad_proxy"` -> exits with `EINVAL` (`22`).
  - Set and clear proxy: `sudo migasfree conf -x "127.0.0.1:8080"` then `sudo migasfree conf -x ""` -> comments out `Proxy` in `migasfree.conf`.
- [ ] **Read configuration (human, JSON, and environment override):**
  ```bash
  migasfree conf
  migasfree conf --json
  MIGASFREE_CLIENT_COMPUTER_NAME="override-host" migasfree conf --json
  ```
  - **Expected:** `--json` prints valid JSON (`server`, `project`, `computer_name`, `user`, `uuid`, `api_protocol`, `manage_devices`, `verify_hostname`, `ca_file`), and `MIGASFREE_CLIENT_COMPUTER_NAME` overrides file/default hostname.

---

## 3. Cryptographic Identity, mTLS & Registration (`import-mtls`, `register`, `remove-keys`)

Run all commands in this section as **`root` (`sudo`)** on Linux or **Administrator** on Windows.

### 3.1 Manual mTLS Import (`import-mtls`) — *If Deploying Pre-Issued mTLS Bundles*

- [ ] **Import valid certificate tar bundle:**
  - Linux: `sudo migasfree import-mtls /path/to/cert.tar -s "$MFC_SERVER"`
  - Windows: `migasfree import-mtls C:\path\to\cert.tar -s $env:MFC_SERVER`
  - **Expected:** Extracts `cert.pem` and `key.pem` into `/var/migasfree-client/mtls/<server>/` (Linux) or `%PROGRAMDATA%\migasfree-client\mtls\<server>\` (Windows); `ca.pem` is fetched when the client downloads the server CA via mTLS provisioning/registration.
- [ ] **Verify private key permissions / ACLs:**
  - Linux: `stat -c "%a %U:%G" /var/migasfree-client/mtls/*/*.pem` -> `key.pem` must be `600 root:root`.
  - Windows: `icacls "$env:PROGRAMDATA\migasfree-client\mtls\*\key.pem"` -> grants access **only** to `NT AUTHORITY\SYSTEM` and `BUILTIN\Administrators` (no `BUILTIN\Users` read access).

### 3.2 Registration & Key Lifecycle (`register`, `remove-keys`)

- [ ] **Non-interactive registration:**
  - Linux: `sudo migasfree register -u "$MFC_REG_USER" -p "$MFC_REG_PASS" -y`
  - Windows: `migasfree register -u $env:MFC_REG_USER -p $env:MFC_REG_PASS -y`
  - **Expected:** Downloads signing keys (`server.pub` and `<project>.pri`), registers computer on server, fetches mTLS credentials if enabled on server, and exits `0`.
- [ ] **Verify signing key permissions / ACLs:**
  - Linux: `stat -c "%a %U:%G" /var/migasfree-client/keys/*/*.pri` -> `600 root:root`.
  - Windows: `icacls "$env:PROGRAMDATA\migasfree-client\keys\*\*.pri"` -> `SYSTEM` and `Administrators` only.
- [ ] **Remove keys and re-register interactively:**
  - Remove current server keys: `sudo migasfree -d remove-keys` (verify directory removed; running again exits with `EACCES` because directory no longer exists).
  - Interactive registration: `sudo migasfree register` -> confirm prompt (`yes`), enter username and hidden password -> computer re-registers cleanly.
  - Test `-a` flag on disposable VM if multiple servers exist: `sudo migasfree remove-keys -a` (followed by `sudo migasfree register -u "$MFC_REG_USER" -p "$MFC_REG_PASS" -y` to restore keys for the next sections).

---

## 4. Signed Server Queries (`label`, `info`, `attributes`, `traits`)

Run as **`root` / Administrator** (reading `<project>.pri` requires administrative access).

### 4.1 Identification Label (`label`)

- [ ] **Rich panel and JSON output:**
  ```bash
  sudo migasfree label
  sudo migasfree label --json
  ```
  - **Expected:** Panel displays `PROJECT/LABEL`, `UUID`, `SERVER`, and `HELPDESK`. `--json` outputs a clean JSON object with no banner.

### 4.2 Computer Information (`info`)

- [ ] **Full info (table, quiet TSV, and JSON):**
  ```bash
  sudo migasfree info
  sudo migasfree -q info
  sudo migasfree info --json
  ```
- [ ] **Individual field queries (spot-check key choices):**
  ```bash
  for k in id uuid name search status sync_end_date fqdn mac_address ip_address cpu architecture ram storage disks product product_system; do
      sudo migasfree -q info "$k" >/dev/null || echo "FAILED: $k"
      sudo migasfree info "$k" --json >/dev/null || echo "FAILED JSON: $k"
  done
  ```
  - **Expected:** Zero failures; every `--json` output parses cleanly via `python3 -m json.tool`.

### 4.3 Assigned Attributes (`attributes`)

- [ ] **All attributes and CID-only:**
  ```bash
  sudo migasfree attributes
  sudo migasfree attributes --cid
  sudo migasfree attributes --json
  sudo migasfree attributes --cid --json
  ```
  - **Expected:** Returns assigned server attributes and CID attribute in both Rich table and valid JSON formats.

### 4.4 Computer Traits (`traits`)

- [ ] **All traits, filtered by prefix, and filtered by key:**
  ```bash
  sudo migasfree traits
  sudo migasfree traits SET
  sudo migasfree traits SET value
  ```
- [ ] **Expected:** Outputs server-assigned traits as read-only JSON without writing `computer_traits.json` (`computer_traits.json` is written under `/var/migasfree-client/` or `%PROGRAMDATA%\migasfree-client\` during `migasfree sync`, verified in Section 7.3).

---

## 5. Local Packages, Catalog & Direct Package Actions (`packages`, `search`, `categories`, `apps`, `install`, `purge`)

### 5.1 Repository Search & Package Queries (`search`, `packages`)

- [ ] **Search package in repositories:**
  - `migasfree search "$TEST_PKG"`
  - **Expected:** Invokes native PMS search (`apt-cache`, `dnf`, `zypper`, `pacman`, `apk`, or `wpt`) and exits `0`.
- [ ] **Available and installed packages (interactive & quiet JSON):**
  ```bash
  migasfree packages --available
  migasfree -q packages --available
  migasfree packages --installed
  migasfree -q packages --installed
  ```
  - **Expected:** Interactive `--installed` renders a 3-column table (`Package Name`, `Version`, `Architecture`) with compound extensions (`.pkg.tar.zst`, `.tar.gz`), `x86_64` architectures, and underscored package names (`lm_sensors`, `wpa_supplicant`) parsed into the right columns. `-q` outputs valid JSON arrays.
- [ ] **Check installation status (`--check`):**
  ```bash
  migasfree packages --check '["bash", "nonexistent-pkg-xyz"]'
  migasfree -q packages --check '["bash", "nonexistent-pkg-xyz"]'
  ```
  - **Expected:** Interactive mode marks installed packages `[✓]` and missing ones `[✗]`; `-q` outputs a JSON array containing only the installed package names. Passing non-array JSON (`'{"a": 1}'`) prints a JSON/text error without crashing.

### 5.2 Software Catalog (`categories`, `apps`)

- [ ] **Categories and Apps (human & JSON):**
  ```bash
  sudo migasfree categories
  sudo migasfree categories --json
  sudo migasfree apps
  sudo migasfree apps -c <CAT_ID>
  sudo migasfree apps --json
  ```
  - **Expected:** Displays catalog categories and application cards (filtered to the client's project); `--json` outputs clean JSON consumable by `migasfree-play`.

### 5.3 Direct Package Install & Purge (`install`, `purge`)

- [ ] **Install and purge in standard mode:**
  - Linux:
    ```bash
    sudo migasfree install "$TEST_PKG"
    sudo migasfree purge "$TEST_PKG"
    ```
  - Windows:
    ```powershell
    migasfree install $TEST_PKG
    migasfree purge $TEST_PKG
    ```
  - **Expected:** Installs/removes the package on the OS, uploads updated software diff/inventory to the server (with zero `AttributeError`), and updates `installed_software.txt` (`0600`).
- [ ] **Install and purge in NDJSON stream mode (`--json`):**
  ```bash
  sudo migasfree install "$TEST_PKG" --json
  sudo migasfree purge "$TEST_PKG" --json
  ```
  - **Expected:** Every single line written to `stdout` is a standalone valid JSON object (NDJSON) with no plain-text diff lines or banners mixed in.

---

## 6. Server Tags & Peripheral Devices (`tags`, `devices`)

### 6.1 Tags Management (`tags`)

- [ ] **Get assigned and available tags:**
  - `sudo migasfree tags -g`
  - **Expected:** Outputs valid JSON with `"assigned"` and `"available"` keys.
- [ ] **Communicate tags without running sync rules (`-c`):**
  - `sudo migasfree tags -c TAG-LAB1`
  - **Expected:** Updates assigned tags on the server without triggering PMS package operations; verify via `sudo migasfree tags -g`.
- [ ] **Set tags and apply deployment rules immediately (`-s`):**
  - `sudo migasfree tags -s TAG-LAB1 TAG-LAB2`
  - **Expected:** Updates tags on server AND immediately executes attribute/fault upload, repository refresh, and mandatory package install/remove rules.
- [ ] **Clear assigned tags:**
  - `sudo migasfree -q tags -c` (with `-q` and no tags, clears assigned tags non-interactively; without `-q` and no tags, opens the interactive prompt).

### 6.2 Devices / Printers Management (`devices`)

- [ ] **Read device views (human & `--json`):**
  ```bash
  sudo migasfree devices
  sudo migasfree devices --json
  sudo migasfree devices --available
  sudo migasfree devices --available --json
  sudo migasfree devices --logical
  sudo migasfree devices --logical --device-id <DEV_ID> --json
  sudo migasfree devices --capabilities <CAP_ID> --json
  ```
- [ ] **Assign, set default, sync printer queue, and unassign:**
  ```bash
  sudo migasfree devices --assign <LOGICAL_ID> --json
  sudo migasfree devices --set-default <LOGICAL_ID> --json
  sudo migasfree sync --devices
  ```
  - **Verification on OS:**
    - Linux: `lpstat -p -d` shows the configured CUPS printer queue and default printer.
    - Windows: `Get-Printer` in PowerShell shows the installed printer queue.
  - **Cleanup:**
    ```bash
    sudo migasfree devices --unassign <LOGICAL_ID> --json
    sudo migasfree sync --devices
    ```
    Verify the managed printer queue is removed cleanly.

---

## 7. Synchronization Lifecycle, Hooks, Formulas & Concurrency (`sync`)

### 7.1 Partial Synchronization Modes

Verify each mutually exclusive partial mode exits `0` and updates its corresponding section on the server dashboard:

- [ ] `sudo migasfree sync --attributes` (`-att`) — evaluates real `bash`/`python` (Linux) and `cmd`/`powershell`/`python` (Windows) property formulas.
- [ ] `sudo migasfree sync --faults` (`-fau`) — executes fault definitions; verify triggered fault appears on the server computer record and clean check does not.
- [ ] `sudo migasfree sync --hardware` (`-hard`) — captures hardware via `lshw`/`dmidecode` (Linux) or WMI/emulator (Windows) and uploads inventory.
- [ ] `sudo migasfree sync --software` (`-soft`) — uploads installed package inventory and history.
- [ ] `sudo migasfree sync --devices` (`-dev`) — reconciles printers/devices.

### 7.2 Full Synchronization (`sync`, `-f`, `--json`, `-d`)

- [ ] **Full interactive sync with debug logging:**
  - Linux: `sudo migasfree -d sync`
  - Windows: `migasfree -d sync`
  - **Expected:** Completes all stages (attributes, faults, repositories, PMS remove/install/update, software inventory, hardware inventory, devices, traits/events, end-of-transmission); check `/var/log/migasfree.log` (`0600` on Linux) or `%PROGRAMDATA%\migasfree-client\migasfree.log` (Windows).
- [ ] **Force package upgrade (`-f`):**
  - `sudo migasfree sync -f`
  - **Expected:** Forces full system package upgrade even if `Auto_Update_Packages = False` in `migasfree.conf`.
- [ ] **Full NDJSON sync (`--json`):**
  - Linux:
    ```bash
    sudo migasfree sync --json | python3 -c "import json, sys; lines=[json.loads(l) for l in sys.stdin]; print('Parsed NDJSON events:', len(lines))"
    ```
  - **Expected:** Every line on `stdout` parses as valid JSON with zero plain-text leakage.

### 7.3 Pre-Sync, Post-Sync & Trait Event Hooks (Positive + Security Negative Checks)

- [ ] **Linux hook & event execution + permission enforcement:**
  ```bash
  sudo mkdir -p /usr/share/migasfree-client/pre-sync.d \
                /usr/share/migasfree-client/post-sync.d \
                /usr/share/migasfree-client/events.d/SET

  # Valid root-owned 0755 hook
  printf '#!/bin/sh\necho "pre-ok" > /run/mfc_pre_hook.stamp\n' | sudo tee /usr/share/migasfree-client/pre-sync.d/10-test.sh >/dev/null
  sudo chmod 0755 /usr/share/migasfree-client/pre-sync.d/10-test.sh

  # Unsafe world-writable 0777 hook (MUST BE REFUSED)
  printf '#!/bin/sh\necho "pwned" > /run/mfc_unsafe_hook.stamp\n' | sudo tee /usr/share/migasfree-client/pre-sync.d/20-unsafe.sh >/dev/null
  sudo chmod 0777 /usr/share/migasfree-client/pre-sync.d/20-unsafe.sh

  sudo migasfree sync
  ```
  - **Expected:** `/run/mfc_pre_hook.stamp` exists, `/run/mfc_unsafe_hook.stamp` **does NOT exist**, and `/var/log/migasfree.log` records `Refusing to run world-writable hook script`.
  - **Event hook check:** Add an `0755` script in `events.d/SET/10-on-set.sh`, change a `SET` attribute/tag on the server, run `sudo migasfree sync`, and verify `.env` (`0600`), `.json` (`0600`), and `10-on-set.sh` execute cleanly. Remove test hooks afterwards.

### 7.4 Kernel Advisory Lock & `SIGKILL` Recovery

- [ ] **Concurrent execution block:**
  - Terminal 1: `sudo migasfree sync`
  - Terminal 2 (while Terminal 1 is mid-sync): `sudo migasfree sync`
  - **Expected:** Terminal 2 immediately detects the active kernel lock (`/run/migasfree-client/migasfree.pid` on Linux or `%PROGRAMDATA%\migasfree-client\tmp\migasfree.pid` on Windows) and exits without corrupting state.
- [ ] **Crash / `SIGKILL` recovery:**
  - Start `sudo migasfree sync`, kill its PID abruptly (`sudo kill -9 <PID>` on Linux or `Stop-Process -Id <PID> -Force` on Windows), and immediately run `sudo migasfree sync` again.
  - **Expected:** Kernel releases the `flock` / `msvcrt` lock automatically upon process death; the second `sync` acquires the lock and succeeds without manual `.pid` file deletion.

---

## 8. Packager Uploads (`upload`)

Run on a machine with packager access to validate single-package and package-set uploads (including cross-project uploads where `--project` differs from the local workstation's OS project).

- [ ] **Upload a single package (`-f`):**
  ```bash
  sudo migasfree upload -u "$MFC_PKG_USER" -p "$MFC_PKG_PASS" -j "$MFC_PROJECT" -s "$MFC_STORE" -f /path/to/sample_1.0_amd64.deb
  ```
  - **Expected:** Fetches `packager.pri` (`0600`) if not cached, binds outer JWE envelope `project` to `$MFC_PROJECT`, uploads package into `$MFC_STORE`, triggers repository metadata update if assigned to deployments, and exits `0`.
- [ ] **Upload a generic non-package asset (`-f`):**
  ```bash
  echo "sample config" > /tmp/sample-asset.txt
  sudo migasfree upload -u "$MFC_PKG_USER" -p "$MFC_PKG_PASS" -j "$MFC_PROJECT" -s "$MFC_STORE" -f /tmp/sample-asset.txt
  rm -f /tmp/sample-asset.txt
  ```
  - **Expected:** Detects non-PMS MIME type (`is_package=False`), stores file in `$MFC_STORE` without creating a `Package` DB record, and exits `0`.
- [ ] **Upload a package set directory with trailing slash and subdirectory (`-r`):**
  ```bash
  mkdir -p /tmp/my-test-bundle/subdir
  cp /path/to/sample_1.0_amd64.deb /tmp/my-test-bundle/
  cp /path/to/extra_1.0_amd64.deb /tmp/my-test-bundle/subdir/
  sudo migasfree upload -u "$MFC_PKG_USER" -p "$MFC_PKG_PASS" -j "$MFC_PROJECT" -s "$MFC_STORE" -r /tmp/my-test-bundle/
  rm -rf /tmp/my-test-bundle
  ```
  - **Expected:** Creates/updates `PackageSet` named `my-test-bundle` (never empty `""` despite trailing `/`), places `extra_1.0_amd64.deb` under `subdir/` inside the store, calls `/api/v1/safe/packages/repos/` returning HTTP `200` (no `404`), and exits `0`.

---

## 9. Multi-PMS Platform Matrix

Before cutting a release, run Sections **5** and **7.2** across each supported Package Management System and verify its repository and keyring artifacts:

| Platform | PMS Class | Keyring / Trust Artifact to Verify | Repository Config File to Verify | Special Checks |
| :--- | :--- | :--- | :--- | :--- |
| **Debian / Ubuntu (APT 2.x)** | `Apt` | `/etc/apt/trusted.gpg.d/<server>.gpg` (`0644`) | `/etc/apt/sources.list.d/migasfree.list` (`[signed-by=...]`) | Multiarch packages (`libc6:amd64`) recognized by `is_installed("libc6")`. |
| **Debian 13 / Ubuntu 24.10+ (APT 3.x)** | `Apt` | `/etc/apt/trusted.gpg.d/<server>.gpg` (`0644`) | `/etc/apt/sources.list.d/migasfree.sources` (`Signed-By:` deb822) | Legacy `migasfree.list` removed automatically when `.sources` is active. |
| **Fedora / RHEL 8–9** | `Dnf` / `Yum` | `/var/migasfree-client/keys/<server>/repositories.pub` (`0644`) + RPM DB | `/etc/yum.repos.d/migasfree.repo` (`gpgkey=file://...`) | Underscored RPM names (`lm_sensors`, `wpa_supplicant`) and `x86_64` parsed accurately. |
| **openSUSE / SLES** | `Zypper` | `/var/migasfree-client/keys/<server>/repositories.pub` (`0644`) + RPM DB | `/etc/zypp/repos.d/migasfree.repo` | Non-interactive refresh and `--no-force-resolution` install. |
| **Arch / Manjaro** | `Pacman` | `pacman-key --list-keys` | `/etc/pacman.d/migasfree.list` + `Include` in `/etc/pacman.conf` | `.pkg.tar.zst` compound extensions parsed accurately in `packages --installed`. |
| **Alpine Linux** | `Apk` | `/etc/apk/keys/<server>.rsa.pub` (`0644`) | `/etc/apk/repositories` | `query_all()` normalizes `apk info -v` (`musl-1.2.4_git...-r4`) to `name_version_arch.apk`; `remove_silent` uninstalls cleanly. |
| **Windows 10 / 11** | `Wpt` | `wpt` GPG keyring (`wpt import-key`) | `%PROGRAMDATA%\wpt\sources.list` | Protected NTFS DACLs on `%PROGRAMDATA%\migasfree-client` (`keys`, `mtls`, `tmp`, hooks); `.cmd`/`.ps1` formulas and `migasfree-play` IPC (`--json`, `-q user-check`). |

---

## See Also

- [CLI Reference](../reference/cli.md)
- [Configuration Reference](../reference/configuration.md)
- [Troubleshooting Guide](troubleshooting.md)
- [Contributing & Automated Unit Tests](../../CONTRIBUTING.md)
