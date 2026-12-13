# Configuration Reference

Complete reference for all migasfree-client configuration options.

## Configuration File Location

| Platform | Path                                            |
| -------- | ----------------------------------------------- |
| Linux    | `/etc/migasfree.conf`                           |
| Windows  | `%PROGRAMDATA%\migasfree-client\migasfree.conf` |

You can override the location with the `MIGASFREE_CONF` environment variable.

## File Format

The configuration file uses INI format with two sections: `[client]` and `[packager]`.

```ini
[client]
Server = https://migasfree.example.com

[packager]
User = packager
```

## Client Section

### Connection Settings

#### Server

**Required**. The migasfree server address. Accepts hostname, IP, or full URL with optional scheme and port.

```ini
# Minimal: scheme defaults to https
Server = migasfree.example.com

# Non-standard HTTPS port
Server = https://migasfree.example.com:8443

# Development without TLS
Server = http://localhost:8000
```

| Property    | Value                       |
| ----------- | --------------------------- |
| Type        | String (host, host:port, or full URL) |
| Default     | `https://localhost`         |
| Environment | `MIGASFREE_CLIENT_SERVER`   |

**Parsing rules:**

- If no scheme is provided, `https` is assumed.
- Port can be embedded directly: `host:port` or `https://host:port`.
- The legacy `Protocol` and `Port` parameters are no longer supported.

---

#### Verify_Hostname

Controls whether TLS/SSL certificate hostname verification (RFC 5280) is enforced.

```ini
Verify_Hostname = False
```

| Property    | Value                               |
| ----------- | ----------------------------------- |
| Type        | Boolean                             |
| Default     | `True`                              |
| Environment | `MIGASFREE_CLIENT_VERIFY_HOSTNAME`   |

> [!WARNING]
> Disabling hostname verification (`Verify_Hostname = False`) leaves network traffic vulnerable to Man-In-The-Middle (MITM) attacks on the local network. Only disable this setting if you are connecting to a test or internal server using a direct IP address or an alias not included in the server certificate's Subject Alternative Name (SAN).

---

### Project Settings

#### Project

The project name that identifies this computer's OS/distribution on the server.

```ini
Project = Ubuntu-22.04
```

| Property    | Value                        |
| ----------- | ---------------------------- |
| Type        | String                       |
| Default     | Auto-detected from OS        |
| Environment | `MIGASFREE_CLIENT_PROJECT`   |

**Auto-detection logic:**

- Linux: `slugify(f'{distro.name()}-{distro.version()}')` (e.g., `ubuntu-22-04`, `fedora-38`)
- Windows: `slugify(f'{platform.system()}-{platform.version()}')` (e.g., `windows-10-0-19045`)

---

#### Computer_Name

Override the computer's hostname for identification.

```ini
Computer_Name = workstation-042
```

| Property    | Value                              |
| ----------- | ---------------------------------- |
| Type        | String                             |
| Default     | System hostname                    |
| Environment | `MIGASFREE_CLIENT_COMPUTER_NAME`   |

---

### Behavior Settings

#### Auto_Update_Packages

Automatically upgrade available packages during sync.

```ini
Auto_Update_Packages = False
```

| Property    | Value                                     |
| ----------- | ----------------------------------------- |
| Type        | Boolean                                   |
| Default     | `True`                                    |
| Environment | `MIGASFREE_CLIENT_AUTO_UPDATE_PACKAGES`   |

**Note:** Use `migasfree sync -f` to force updates when this is `False`.

---

#### Manage_Devices

Enable device management (printers, etc.) during sync.

```ini
Manage_Devices = True
```

| Property    | Value                               |
| ----------- | ----------------------------------- |
| Type        | Boolean                             |
| Default     | `True`                              |
| Environment | `MIGASFREE_CLIENT_MANAGE_DEVICES`   |

---

#### Upload_Hardware

Upload hardware inventory information to the server.

```ini
Upload_Hardware = True
```

| Property    | Value                                |
| ----------- | ------------------------------------ |
| Type        | Boolean                              |
| Default     | `True`                               |
| Environment | `MIGASFREE_CLIENT_UPLOAD_HARDWARE`   |

---

### Proxy Settings

#### Proxy

HTTP proxy for connecting to the migasfree server.

```ini
Proxy = 192.168.1.100:8080
```

| Property    | Value                      |
| ----------- | -------------------------- |
| Type        | String (host:port)         |
| Default     | (none)                     |
| Environment | `MIGASFREE_CLIENT_PROXY`   |

**Format:** `host:port` or `http://host:port`

---

#### Package_Proxy_Cache

Proxy/cache server for package downloads (e.g., apt-cacher-ng).

```ini
Package_Proxy_Cache = apt-cacher.local:3142
```

| Property    | Value                                    |
| ----------- | ---------------------------------------- |
| Type        | String (host:port)                       |
| Default     | (none)                                   |
| Environment | `MIGASFREE_CLIENT_PACKAGE_PROXY_CACHE`   |

This is applied to repository URLs, not to the migasfree API.

---

### Debugging

#### Debug

Enable debug logging and verbose output.

```ini
Debug = True
```

| Property    | Value                      |
| ----------- | -------------------------- |
| Type        | Boolean                    |
| Default     | `False`                    |
| Environment | `MIGASFREE_CLIENT_DEBUG`   |

Logs are written to `/var/log/migasfree.log` (Linux) or `%PROGRAMDATA%\migasfree-client\migasfree.log` (Windows).
Since version 5.0, these logs are structured using standard Python logging and terminal output is formatted using [Rich](https://github.com/Textualize/rich).

---

## Packager Section

Settings for package uploading functionality.

### User

Username for package upload authentication.

```ini
[packager]
User = packager
```

| Property    | Value                       |
| ----------- | --------------------------- |
| Type        | String                      |
| Default     | (none)                      |
| Environment | `MIGASFREE_PACKAGER_USER`   |

---

### Password

Password for package upload authentication.

```ini
Password = secret
```

| Property    | Value                           |
| ----------- | ------------------------------- |
| Type        | String                          |
| Default     | (none)                          |
| Environment | `MIGASFREE_PACKAGER_PASSWORD`   |

> ⚠️ **Security**: Consider using environment variables instead of storing passwords in configuration files.

---

### Packager-Project

Default project for package uploads.

```ini
Project = Ubuntu-22.04
```

| Property    | Value                                         |
| ----------- | --------------------------------------------- |
| Type        | String                                        |
| Default     | `None` (prompted interactively during upload) |
| Environment | `MIGASFREE_PACKAGER_PROJECT`                  |

---

### Store

Default store for package uploads.

```ini
Store = production
```

| Property    | Value                                         |
| ----------- | --------------------------------------------- |
| Type        | String                                        |
| Default     | `None` (prompted interactively during upload) |
| Environment | `MIGASFREE_PACKAGER_STORE`                    |

---

## Complete Example

```ini
#
# migasfree-client configuration
#

[client]
# Server connection (scheme and port are optional)
Server = migasfree.example.com
# Server = https://migasfree.example.com:8443   # non-standard port
# Server = http://localhost:8000                 # development

# Project (auto-detected if not specified)
# Project = Ubuntu-22.04

# Optional: Override hostname
# Computer_Name = custom-name

# Behavior
Auto_Update_Packages = True
Manage_Devices = True
Upload_Hardware = True

# Proxy (if needed)
# Proxy = proxy.example.com:8080
# Package_Proxy_Cache = apt-cacher.local:3142

# Debugging
Debug = False

[packager]
# Package upload credentials (optional)
# User = packager
# Password = secret
# Store = main
```

## Boolean Values

Boolean options accept the following values:

| True                     | False                       |
| ------------------------ | --------------------------- |
| `True`, `true`, `TRUE`   | `False`, `false`, `FALSE`   |
| `Yes`, `yes`, `YES`      | `No`, `no`, `NO`            |
| `On`, `on`, `ON`         | `Off`, `off`, `OFF`         |
| `1`                      | `0`                         |
| `Y`, `y`                 | `N`, `n`                    |

## Permissions

The configuration file should be readable by the user running migasfree commands:

```bash
# Typical permissions
sudo chmod 644 /etc/migasfree.conf

# If file contains passwords, restrict access
sudo chmod 600 /etc/migasfree.conf
```

## See Also

- [Environment Variables](environment-variables.md)
- [CLI Reference](cli.md)
- [Getting Started](../getting-started.md)
