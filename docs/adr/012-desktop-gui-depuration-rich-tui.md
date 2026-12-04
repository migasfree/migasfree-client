# ADR 012: Depuration of Desktop GUI Logic and TUI Modernization with Rich

## Status

Accepted

## Context

`migasfree-client` is a high-privilege system daemon and CLI utility. Over time, several graphical desktop features had infiltrated the codebase:
- `migasfree label`: Generated temporary HTML files in `/tmp/label.html` and spawned graphical desktop web browsers (`xdg-open` on Linux, `cmd /c start` on Windows).
- `migasfree tags`: Relied on external binary dialog systems (`zenity` or `dialog`) when invoked interactively, which introduced heavy desktop dependencies and broke non-interactive environments.
- Packaging configurations (`stdeb.cfg.d`, `setup.cfg.d`, `bin/PKGBUILD`) mandated runtime dependencies on `dialog` and suggested `zenity`.

Graphical and desktop-centric workflows properly belong in the dedicated user desktop application (`migasfree-play`), not in the headless, core CLI client.

## Decision

1. **Depurate `migasfree label`**:
   - Remove HTML template generation, temporary file creation in `/tmp`, and browser launching logic.
   - Make the Rich Panel card (`_show_console_label`) the default human-readable terminal output.
   - Retain structured JSON output (`--json`) for machine-readable consumption by GUI clients such as `migasfree-play`.
2. **Modernize `migasfree tags` with Rich TUI**:
   - Replace external `zenity` and `dialog` dependencies with a native, interactive terminal selector powered by `rich.table.Table`.
   - Implement toggles by item index, `all`, `none`, Enter to confirm, and `q` to abort.
   - Fall back gracefully to non-interactive mode when `sys.stdin.isatty()` is `False`.
3. **Deprecate GUI Helpers and Remove Packaging Dependencies**:
   - Remove `is_zenity()` from `migasfree_client.utils.session`.
   - Remove `dialog` and `zenity` from all packaging manifests across Debian/Ubuntu, RPM distributions (Fedora, CentOS, openSUSE), and Arch Linux (`PKGBUILD`).

## Consequences

### Positive
- Zero external GUI or dialog process dependencies for the CLI client.
- Cleaner, more reliable headless execution in server, container, and SSH environments.
- Reduced packaging attack surface and smaller package installation footprint.
- Proper architectural boundary: desktop presentation is delegated to `migasfree-play`.

### Negative
- Users running `migasfree tags` from a terminal without arguments will interact with a text-based checklist instead of a GTK `zenity` popup window.
