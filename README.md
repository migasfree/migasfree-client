# migasfree-client

[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)
[![Python 3.6+](https://img.shields.io/badge/python-3.6+-blue.svg)](https://www.python.org/downloads/)
[![GitHub issues](https://img.shields.io/github/issues/migasfree/migasfree-client)](https://github.com/migasfree/migasfree-client/issues)

A systems management client that synchronizes computers with a [migasfree server](https://github.com/migasfree/migasfree) for centralized software deployment, hardware/software inventory, and device management.

## Table of Contents

- [Quick Start](#quick-start)
- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Configuration](#configuration)
- [Commands](#commands)
- [mTLS Authentication](#mtls-authentication)
- [Troubleshooting](#troubleshooting)
- [Documentation](#documentation)
- [License](#license)

## Quick Start

```bash
# Install
pip install migasfree-client

# Configure
sudo nano /etc/migasfree.conf
# Set: Server = your-migasfree-server.example.com

# Register
sudo migasfree register -u admin

# Synchronize
sudo migasfree sync
```

## Features

- **Software Deployment** - Install, update, and remove packages centrally
- **Hardware Inventory** - Automatic hardware information capture
- **Software Inventory** - Track all installed packages
- **Device Management** - Configure printers and peripherals
- **Fault Monitoring** - Centralized error and fault reporting
- **Cross-Platform** - Linux (Debian, Ubuntu, Fedora, openSUSE, Arch, Alpine) and Windows 10+
- **Secure Communication** - mTLS, JWS signing, and JWE encryption

## About migasfree

migasfree is a systems management system used in production at `Ayuntamiento de Zaragoza` (Spain) for managing thousands of desktops running [AZLinux](http://zaragozaciudad.net/azlinux) (Debian-based).

Learn more about systems management:

- [Systems management](http://en.wikipedia.org/wiki/Systems_management)
- [List of systems management systems](http://en.wikipedia.org/wiki/List_of_systems_management_systems)

## Requirements

- Linux distribution (Fedora, openSUSE, Ubuntu, Debian, Arch, Alpine) or Windows >= 10
- Python >= 3.6
- lshw >= B.02.15 (or [LsHw Windows Emulator](https://github.com/migasfree/lshw-windows-emulator) for Windows)
- dmidecode

**Additional Windows requirements:**

- python-magic-bin
- pywin32
- psutil

## Installation

```bash
# From PyPI
pip install migasfree-client

# Verify installation
migasfree version
```

See [INSTALL](INSTALL) for distribution-specific instructions.

## Commands

The `migasfree` command provides several subcommands:

| Command                          | Description                                     |
| -------------------------------- | ----------------------------------------------- |
| `migasfree register -u USER`     | Register computer at server with specified user |
| `migasfree sync`                 | Synchronize computer with server                |
| `migasfree sync -f`              | Synchronize and force package upgrades          |
| `migasfree sync -dev`            | Synchronize computer devices                    |
| `migasfree sync -hard`           | Synchronize hardware information                |
| `migasfree sync -soft`           | Upload software inventory                       |
| `migasfree sync -att`            | Upload attributes information                   |
| `migasfree sync -fau`            | Upload faults information                       |
| `migasfree search PATTERN`       | Search package in repositories                  |
| `migasfree install PACKAGE...`   | Install one or more packages                    |
| `migasfree purge PACKAGE...`     | Purge (completely remove) one or more packages  |
| `migasfree traits [PREFIX [KEY]]`| Get computer traits at server                   |
| `migasfree attributes [OPTIONS]` | Get assigned organizational attributes          |
| `migasfree label [OPTIONS]`      | Show computer identification label              |
| `migasfree version`              | Show version info                               |
| `migasfree conf [OPTIONS]`       | View or modify client configuration options     |
| `migasfree tags -g`              | Get tags from server (JSON format)              |
| `migasfree tags -s [TAG...]`     | Set tags on server (command line or interactive)|
| `migasfree tags -c [TAG...]`     | Communicate tags to server (interactive/batch)  |
| `migasfree apps [OPTIONS]`       | Query software catalog available applications   |
| `migasfree categories [OPTIONS]` | Query software catalog application categories   |
| `migasfree devices [OPTIONS]`    | Query, assign or configure devices / printers   |
| `migasfree packages [OPTIONS]`   | Query local and remote package details          |
| `migasfree user-check [OPTIONS]` | Verify user authentication and privileges       |
| `migasfree network [OPTIONS]`    | Retrieve network telemetry and interfaces       |
| `migasfree upload -f FILE`       | Upload file to server                           |
| `migasfree upload -r DIR`        | Upload directory to server                      |
| `migasfree info [KEY]`           | Retrieve computer info at server                |
| `migasfree remove-keys`          | Remove client keys                              |
| `migasfree remove-keys -a`       | Remove client keys from all servers             |
| `migasfree import-mtls FILE`     | Import mTLS certificate from tar file           |
| `migasfree eval FILE`            | Execute isolated Python script in client env    |

**Global options:**

- `-d, --debug`: Enable debug mode
- `-q, --quiet`: Enable silent mode (no verbose output)

## Configuration

The configuration file is located at:

- **Linux**: `/etc/migasfree.conf`
- **Windows**: `%PROGRAMDATA%\migasfree-client\migasfree.conf`

You can override the configuration file path using the `MIGASFREE_CONF` environment variable.

**[client] section:**

| Option                 | Default         | Description                                      |
| ---------------------- | --------------- | ------------------------------------------------ |
| `Server`               | https://localhost | migasfree server URL or hostname (e.g. `https://migasfree.example.com`) |
| `Project`              | (auto-detected) | Project name (e.g., Ubuntu-20.04)                |
| `Auto_Update_Packages` | True            | Auto update packages during sync                 |
| `Manage_Devices`       | True            | Manage devices (printers, etc.)                  |
| `Upload_Hardware`      | True            | Upload hardware information to server            |
| `Computer_Name`        | (hostname)      | Override computer name                           |
| `Verify_Hostname`      | True            | Enforce RFC 5280 TLS certificate hostname verification |
| `Debug`                | False           | Enable debug logging                             |
| `Proxy`                | (empty)         | System proxy (e.g., 192.168.1.100:8080)          |
| `Package_Proxy_Cache`  | (empty)         | Package proxy cache (e.g., apt-cacher)           |

**[packager] section:**

| Option     | Description                     |
| ---------- | ------------------------------- |
| `User`     | Username for uploading packages |
| `Password` | Password for uploading packages |
| `Project`  | Default project for uploads     |
| `Store`    | Default store for uploads       |

## mTLS Authentication

migasfree-client supports mutual TLS (mTLS) authentication for secure client-server communication.

**Importing certificates manually:**

```bash
migasfree import-mtls /path/to/certificate.tar
```

**Certificate paths:**

| Platform | Path                                   |
| -------- | -------------------------------------- |
| Linux    | `/var/migasfree-client/mtls/`          |
| Windows  | `%PROGRAMDATA%\migasfree-client\mtls\` |

The mTLS certificates are automatically fetched during computer registration if the server supports mTLS.

## How It Works

How can you change the software configuration of machines with migasfree?

When an user opens a graphic session in the machine, migasfree client queries the migasfree Server and it responds with a code survey to execute in the client, created _ad hoc_ for this client after consulting the database.

This code survey is executed in the client and basically configures the repositories of packages (rpm or deb). Previously, these repositories have been created for the server when the migasfree's administrator configures a repository.

A repository in migasfree server defines the packages that should be installed, updated or removed in the clients in function of attributes of client computer: **HOSTNAME**, **USER**, **LDAP CONTEXT**, **VIDEO CARD**, ... (the administrator defines the properties that he wants to use in his organization).

All changes of configuration in the clients are made through packages. Therefore it is necessary that you know how create packages in order to change the configuration of the machines that you want administrate. You can consider hiring a professional, this is the hard work, you were warned!

## Example Use Case

For example: You want change the Firefox homepage in all PCs in a range of IPs.

1. You must create a package (for example `myorg-firefox-1-0.rpm` or `myorg-firefox_1-0.deb`). You must investigate which files need to be modified and allow the package to perform the task of changing the configuration. This is hard work!

2. You must upload your package to the server. This is simple!

3. You must create a repository in migasfree server. Add your package `myorg-firefox` and define the range of IPs. This is easy!

4. _Voilà!_ When a user opens a graphic session and his IP is in range, migasfree client install the package.

## Troubleshooting

**Enable debug mode:**

```bash
sudo migasfree sync -d
```

**Common issues:**

| Problem                  | Solution                                                                       |
| ------------------------ | ------------------------------------------------------------------------------ |
| "Connection refused"     | Check `Server` setting and network connectivity                                |
| "401 Unauthorized"       | Re-register: `sudo migasfree remove-keys && sudo migasfree register -u admin`  |
| "SSL certificate error"  | Install CA certificate or check system time                                    |
| "Project not found"      | Set `Project` in config or ask admin to create it                              |

For detailed troubleshooting, see the [Troubleshooting Guide](docs/how-to/troubleshooting.md).

## Documentation

- **Full Documentation**: [docs/](docs/) directory
- **Getting Started**: [docs/getting-started.md](docs/getting-started.md)
- **CLI Reference**: [docs/reference/cli.md](docs/reference/cli.md)
- **Configuration**: [docs/reference/configuration.md](docs/reference/configuration.md)
- **Architecture**: [docs/explanation/architecture.md](docs/explanation/architecture.md)
- **ADR**: [Architecture Decision Records](docs/adr/)
- **External**: [Fun with migasfree](http://fun-with-migasfree.readthedocs.org/) (Spanish)

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for development guidelines.

## License

migasfree-client is free software released under the [GNU GPL v3](LICENSE).

## Authors

See [AUTHORS](AUTHORS) file.
