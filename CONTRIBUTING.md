# Contributing to Migasfree Client

Thank you for your interest in contributing to Migasfree Client! We welcome contributions from the community.

## Getting Started

1.  **Fork the repository** on GitHub.
2.  **Clone your fork** locally:
    ```bash
    git clone https://github.com/your-username/migasfree-client.git
    cd migasfree-client
    ```
3.  **Set up a virtual environment**:
    ```bash
    python3 -m venv .venv
    source .venv/bin/activate
    ```
4.  **Install dependencies**:
    ```bash
    pip install --upgrade pip
    pip install -e .[dev]
    ```

## Development Workflow

1.  Create a new branch for your feature or bugfix:
    ```bash
    git checkout -b my-feature-branch
    ```
2.  Make your changes.
3.  Ensure your code follows the project's style and passes all checks.

## Testing

We use `pytest` with `pytest-cov` and `pytest-mock` for testing. Run the full test suite with:

```bash
pytest
```

Ensure all tests pass and test coverage remains above the mandatory 60% threshold before submitting your changes.

### Shared Fixtures (`tests/conftest.py`)

- **Module-level isolation**: Redirects `settings` paths (`CONF_FILE`, `KEYS_PATH`, `TMP_PATH`, etc.) to a temporary directory on import so tests never modify `/etc`, `/run`, or `/var`.
- `tmp_dir`: Per-test temporary directory cleaned up automatically after each test.
- `private_key_path` & `public_key_path`: Ephemeral RSA keypairs generated on-the-fly with `jwcrypto.jwk` for testing JWS signatures and JWE payloads.

### End-to-End Field Validation

Because OS-level integrations (PAM/Win32 authentication, kernel locks, native PMS operations, CUPS/Windows print spoolers, mTLS/JWS/JWE against a live server, and `migasfree-play` NDJSON streams) cannot be proven by unit mocks alone, validate releases and system-level changes against a staging server using the [End-to-End Field Validation Guide](docs/how-to/e2e-validation.md).

## Code Style and Quality

We use `ruff` for linting and formatting (with `pyproject.toml` also defining `[tool.mypy]` configuration if you choose to run `mypy` separately).

### Linting & Formatting

Check for linting errors:

```bash
ruff check .
```

Format your code:

```bash
ruff format .
```

## Submitting a Pull Request

1.  Push your branch to your fork:
    ```bash
    git push origin my-feature-branch
    ```
2.  Open a Pull Request against the `master` (or `REST-API`) branch on the original repository.
3.  Describe your changes clearly in the PR description.
4.  Wait for review and address any feedback.

## Reporting Issues

If you find a bug or have a feature request, please open an issue on the GitHub repository.
