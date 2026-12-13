# Getting Started with migasfree-client

This guide will walk you through installing migasfree-client, configuring it to connect to your server, and performing your first synchronization.

## Prerequisites

Before you begin, ensure you have:

- A running migasfree server (ask your administrator for the server address)
- Administrator/root privileges on your computer
- Python 3.6 or higher (usually pre-installed on modern systems)

## Installation

### Debian/Ubuntu

```bash
# From the official repository (if available)
sudo apt update
sudo apt install migasfree-client

# Or using pip
sudo pip3 install migasfree-client
```

### Fedora

```bash
# Using pip
sudo pip3 install migasfree-client

# Or from RPM (if available)
sudo dnf install migasfree-client
```

### Arch Linux

```bash
# Using pip
sudo pip3 install migasfree-client

# Or from AUR
yay -S migasfree-client
```

### Windows 10+

```powershell
# Open PowerShell as Administrator
pip install migasfree-client

# Install additional Windows dependencies
pip install python-magic-bin pywin32 psutil
```

### Verify Installation

```bash
migasfree version
```

Expected output:

```text
migasfree version: 5.0.0
...
```
*(Followed by the active configuration summary; pass `migasfree -q version` to print only `5.0.0`.)*

## Configuration

### Step 1: Locate the Configuration File

| Platform | Configuration File Path                         |
| -------- | ----------------------------------------------- |
| Linux    | `/etc/migasfree.conf`                           |
| Windows  | `%PROGRAMDATA%\migasfree-client\migasfree.conf` |

### Step 2: Edit the Configuration

```bash
# Linux
sudo nano /etc/migasfree.conf

# Windows (PowerShell as Admin)
notepad $env:PROGRAMDATA\migasfree-client\migasfree.conf
```

### Step 3: Set Required Options

```ini
[client]
# Your migasfree server address (required; defaults to https:// if no scheme is given)
Server = migasfree.example.com

# Project name (optional - auto-detected from OS)
# Project = Ubuntu-22.04
```

### Minimal Configuration Example

```ini
[client]
Server = migasfree.example.com
```

## Registration

Before synchronizing, you must register your computer with the server.

```bash
sudo migasfree register -u admin
```

You will be asked to confirm the configuration options (`/etc/migasfree.conf`) and then prompted for:

1. **Password**: Your migasfree server password for `admin` (if `-u` is omitted, you are prompted for both user and password).

Expected output:

```text
Key /var/migasfree-client/keys/migasfree.example.com/server.pub created!
Key /var/migasfree-client/keys/migasfree.example.com/Ubuntu-22.04.pri created!
Computer registered at server
mTLS certificates downloaded
```

> **Note**: If your server supports mTLS, certificates will be automatically downloaded during registration.

## Your First Synchronization

Now you can synchronize your computer with the server:

```bash
sudo migasfree sync
```

This command will:

1. ✅ Upload computer attributes (hostname, IP, user, etc.)
2. ✅ Check for fault conditions
3. ✅ Configure package repositories
4. ✅ Remove unwanted and install mandatory packages
5. ✅ Update packages (if enabled)
6. ✅ Upload software inventory
7. ✅ Upload hardware information (if requested)
8. ✅ Configure devices (printers, etc.)

### Synchronization Flow

```mermaid
sequenceDiagram
    participant Client
    participant Server
    Client->>Server: Check Availability (if agent active)
    Client->>Client: Pre-Sync Scripts
    Client->>Server: Upload Attributes
    Client->>Server: Upload Faults
    Client->>Server: Get Repositories
    Client->>Client: Remove/Install & Update Packages
    Client->>Server: Upload Software Inventory
    Client->>Server: Upload Hardware (if required)
    Client->>Server: Sync Devices & Fetch Traits
    Client->>Client: Event & Post-Sync Scripts
    Client->>Server: Upload Execution Errors & End Sync / EOT
```

### Synchronization Output

```text
➔ Getting computer ID...
  ✓ [OK]
➔ Evaluating attributes...
  ✓ [OK] HST: mycomputer
  ✓ [OK] USR: admin
  ✓ [OK] NET: 192.168.1.100
➔ Getting repositories...
  ✓ [OK]
➔ Updating packages...
  ✓ [OK]
⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯
```

## Next Steps

Now that you have migasfree-client running, you can:

### Learn More

- 📚 [Tutorial: Your First Synchronization](tutorials/first-sync.md)
- 🔐 [Security Model & mTLS](explanation/security.md)

### Common Tasks

- 🔧 [How to troubleshoot sync issues](how-to/troubleshooting.md)
- 🔧 [How to automate synchronization](how-to/automation.md)

### Reference

- 📖 [All CLI commands](reference/cli.md)
- 📖 [All configuration options](reference/configuration.md)
- 📖 [Environment variables](reference/environment-variables.md)

## Quick Command Reference

| Command                     | Description                  |
| --------------------------- | ---------------------------- |
| `migasfree sync`            | Synchronize with server      |
| `migasfree sync -f`         | Force package updates        |
| `migasfree search PATTERN`  | Search for packages          |
| `migasfree install PACKAGE` | Install a package            |
| `migasfree label`           | Show computer identification |
| `migasfree version`         | Show version info            |

## Getting Help

If you encounter issues:

1. **Enable debug mode**: `sudo migasfree sync -d`
2. **Check logs**: `/var/log/migasfree.log` (Linux) or `%PROGRAMDATA%\migasfree-client\migasfree.log` (Windows)
3. **See troubleshooting**: [Troubleshooting Guide](how-to/troubleshooting.md)
4. **Report issues**: [GitHub Issues](https://github.com/migasfree/migasfree-client/issues)
