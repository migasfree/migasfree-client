# Security Model

This document explains the security architecture of migasfree-client and how it protects communications between clients and the server.

## Security Overview

migasfree-client implements a defense-in-depth security model with multiple layers of protection:

| Layer           | Technology | Purpose                  |
| --------------- | ---------- | ------------------------ |
| Transport       | TLS/HTTPS  | Encrypt network traffic  |
| Authentication  | mTLS       | Verify client identity   |
| Integrity       | JWS (RSA)  | Prevent message tampering|
| Confidentiality | JWE (RSA)  | Protect sensitive data   |

## Transport Security (TLS)

All communications use HTTPS when configured:

```ini
[client]
Server = https://migasfree.example.com
```

### Certificate Validation

By default, the client validates server certificates:

- Certificate must be signed by a trusted CA
- Certificate hostname must match server
- Certificate must not be expired

### Self-Signed Certificates

For self-signed server certificates:

```bash
# Install your CA certificate (Linux)
sudo cp your-ca.crt /usr/local/share/ca-certificates/
sudo update-ca-certificates
```

## Mutual TLS (mTLS)

mTLS provides strong client authentication using X.509 certificates.

### How It Works

```text
┌────────────┐                       ┌────────────┐
│   Client   │                       │   Server   │
│            │───── Hello ──────────►│            │
│            │◄──── Server Cert ─────│            │
│            │───── Client Cert ────►│            │  ◄── Server verifies
│            │◄──── Encrypted ───────│            │      client identity
│            │───── Data ───────────►│            │
└────────────┘                       └────────────┘
```

### Provisioning Flow

The complete mTLS certificate provisioning sequence:

```mermaid
sequenceDiagram
    participant C as migasfree-client
    participant S as migasfree-server

    C->>C: Generate hardware UUID
    C->>S: POST /api/v1/public/keys/project/<br/>(username + password + project)
    S-->>C: Signing keys (JWS)

    C->>C: Save keys to /var/migasfree-client/keys/

    C->>S: POST /api/v1/safe/computers/<br/>(uuid + name + ip + credentials)
    S-->>C: Computer ID

    C->>S: POST /manager/v1/public/mtls/computer-tokens<br/>(admin credentials + computer UUID)
    S-->>C: One-time enrollment token

    C->>S: GET /manager/v1/public/ca<br/>(bootstrap CA download)
    S-->>C: CA certificate

    C->>S: POST /manager/v1/public/mtls/computer-certificates<br/>(enrollment token + random P12 password)
    S-->>C: Tar archive containing encrypted PKCS#12 bundle

    C->>C: Extract P12 → cert.pem + key.pem
    C->>C: Switch to HTTPS + mTLS
```

### Certificate Files

```text
/var/migasfree-client/mtls/server.example.com/
├── cert.pem    # Client certificate
├── key.pem     # Client private key (mode 600)
└── ca.pem      # CA certificate
```

### Importing Certificates

Administrators provide certificates as a tar archive:

```bash
sudo migasfree import-mtls /path/to/certs.tar
```

The archive must contain a PKCS#12 (`.p12`) certificate bundle. The importer rejects symlinks, hardlinks, device nodes, and path-traversal entries before extracting only the regular `.p12` file and converting it to `cert.pem` and `key.pem` (`0600`).

### Key Security

Private keys are protected:

```bash
# Correct permissions
$ ls -la /var/migasfree-client/mtls/*/key.pem
-rw------- 1 root root 1704 Jan 15 10:30 key.pem
```

The client enforces `0600` permissions on private keys.

#### CLI Execution Implications

Because the mTLS private key and JWS signing keys are strictly locked down to `root`, **any migasfree-client command that requires network communication with the server MUST be executed with `sudo` or as the `root` user.**

This includes structurally "read-only" commands such as `migasfree apps` and `migasfree traits`. If a standard user attempts to execute them, the internal HTTP client will be unable to read the certificates and the execution will safely abort with an `EPERM` error, protecting against identity spoofing.

## Message Signing (JWS) & Encryption (JWE)

All authenticated (`safe=True`) API requests and responses are both signed with JSON Web Signature (JWS) and encrypted with JSON Web Encryption (JWE) via `secure.wrap()` / `secure.unwrap()`.

### Purpose

- **Integrity**: Detect message tampering
- **Authentication**: Verify message origin
- **Confidentiality**: Protect payloads in transit with asymmetric key exchange + symmetric content encryption
- **Fail-Closed Verification**: `UrlRequest._evaluate_response()` rejects any `safe=True` response missing the signed/encrypted `msg` envelope with `errno.EBADMSG`, and `secure.unwrap()` verifies that the cryptographically signed `jws_token` payload matches `jwt['data']` before returning it.

### Key Pairs

```text
/var/migasfree-client/keys/server.example.com/
├── server.pub      # Server's public key (verifies server responses & encrypts requests)
└── MyProject.pri   # Project's private key (signs client requests & decrypts responses)
```

### Flow

**Request (Client → Server):**

```text
1. Client creates JSON payload
2. Signs payload with project private key (JWS, RS256)
3. Encrypts claims + JWS token with server public key (JWE, RSA-OAEP-256 + A256CBC-HS512)
4. Sends wrapped envelope to server
5. Server decrypts with server private key and verifies JWS with project public key
```

**Response (Server → Client):**

```text
1. Server creates JSON response
2. Signs with server private key (JWS, RS256) and encrypts with project public key (JWE)
3. Sends wrapped envelope to client
4. Client decrypts with project private key, verifies JWS with server public key, and checks payload parity
```

### Algorithms

| Purpose            | Algorithm     |
| ------------------ | ------------- |
| Signature (JWS)    | RS256         |
| Key Exchange (JWE) | RSA-OAEP-256  |
| Content Encryption | A256CBC-HS512 |

## Code Execution Security

The server can send code for clients to execute (for attribute evaluation and fault detection). This is a powerful feature with security implications.

### Trust Model

> ⚠️ **Important**: Clients execute code from the server with the privileges of the migasfree process (typically root).

This means:

- Only trusted servers should be configured
- Server security is critical
- Network security prevents MITM attacks

### Input Sanitization & Runtime Isolation

The client hardens filesystem and shell boundaries:

- **Path sanitization** (`utils/data.py:sanitize_path`): strips `..` traversal segments, normalizes path separators, removes leading slashes, replaces Windows-illegal characters, and returns a safe relative path string.
- **Runtime temporary directory** (`settings.py`): on Linux when running as `root` (and `/run` exists), `TMP_PATH` is isolated under `/run/migasfree-client` with `0700` permissions; repository signing keys are stored in deterministic directories (`/etc/apt/trusted.gpg.d/`, `/var/migasfree-client/keys/<server>/`, `/etc/apk/keys/`) with explicit permissions, and file uploads stream directly from disk via `MultipartEncoder`.
- **Event environment files** (`cli/sync.py:to_env`): validates trait keys against `^[A-Za-z0-9_]+$` and quotes all values with `shlex.quote()` before writing `events.d/.env`.

## Best Practices

### For Administrators

1. **Always use HTTPS** in production:

   ```ini
   Server = https://migasfree.example.com
   ```

2. **Enable mTLS** for strong client authentication

3. **Secure the server** - it controls all clients

4. **Monitor certificates** - renew before expiration

5. **Use strong passwords** for the packager account

### For Packagers

1. **Protect packager credentials**:
   - Use environment variables instead of config file
   - Never commit credentials to version control

2. **Sign packages** before upload (if your PMS supports it)

### For Security Auditors

Key areas to review:

| Area        | Files             | Concern                    |
| ----------- | ----------------- | -------------------------- |
| mTLS        | `mtls.py`         | Certificate handling       |
| Crypto      | `secure.py`       | Algorithm selection        |
| HTTP        | `url_request.py`  | Certificate validation     |
| Code exec   | `services/evaluator.py` | `CodeEvaluatorService.eval_code` |
| Permissions | Various           | File permission handling   |

## Known Considerations

### CA Certificate Bootstrap

During initial registration, the CA certificate is downloaded without verification (chicken-and-egg problem):

```python
# In mtls.py - intentional for bootstrapping
response = requests.get(url, verify=False)
```

**Mitigation**: Use the `import-mtls` command to import trusted certificates instead.

### Privilege Level

migasfree-client typically runs as root to:

- Install/remove packages
- Modify system configuration
- Configure devices

This is necessary for its function but increases the impact of any vulnerability.

## Incident Response

If you suspect a security issue:

1. **Disconnect** affected computers from network
2. **Revoke** mTLS certificates on the server
3. **Check** server logs for unauthorized access
4. **Re-register** computers after investigation
5. **Report** vulnerabilities to maintainers

## See Also

- [Architecture Overview](architecture.md)
- [Configuration Reference](../reference/configuration.md)
- [Troubleshooting mTLS Issues](../how-to/troubleshooting.md#mtls-issues)
