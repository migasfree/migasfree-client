# CLI Command: tags

> **Namespace:** `migasfree tags`
> **Access Privilege:** **Root / Administrator**
> **Scope:** Multi-platform (Linux & Windows)

---

## 1. Overview

Tags allow administrators to classify systems on the server. The `tags` subcommand lets the client read assigned tags, view available tags on the server, and assign custom tags to group systems dynamically.

---

## 2. CLI Usage Reference

```bash
migasfree tags [options]
```

> [!IMPORTANT]
> The `tags` command requires **exactly one** of the following mutually exclusive operation arguments:

| Parameter | Type | Required | Default | Description |
| :--- | :--- | :--- | :--- | :--- |
| `-g`, `--get` | `Flag` | Yes (if no other) | `False` | Retrieves and prints currently assigned tags from the server in JSON format. |
| `-s`, `--set` | `Array` (optional args) | Yes (if no other) | `None` | Replaces assigned tags on the server and applies returned sync rules locally. Without args in a TTY, opens an interactive checklist. |
| `-c`, `--communicate` | `Array` (optional args) | Yes (if no other) | `None` | Replaces assigned tags on the server without applying sync rules locally. Without args in a TTY, opens an interactive checklist. |

---

## 3. Interaction Logic

### Get Assigned Tags (`-g` / `--get`)

- **Trigger**: `migasfree tags -g`
- **Network calls**: `POST` to `/api/v1/safe/computers/tags/assigned/` and `/api/v1/safe/computers/tags/available/` passing computed computer ID, followed by `POST` to `/api/v1/safe/eot/`.
- **System behavior**: Downloads assigned and available tags and outputs `{"assigned": ..., "available": ...}` to `stdout` in JSON format.

### Set Tags (`-s` / `--set`)

- **Trigger**: `migasfree tags -s [tag1 tag2...]`
- **Validation**: Enforces strict `prefix-value` syntax (each tag must contain a hyphen `-` separating prefix from value; e.g. `location-room101`, `dept-sales`). Passing `""` clears all tags.
- **Interactive Mode**: If executed without tag arguments in a TTY terminal (`migasfree tags -s`), queries assigned and available tags from the server and renders an interactive terminal checklist via `rich.table.Table`. Users can toggle tags by index number, toggle `all` / `none`, press Enter to confirm, or `q` to abort. In non-interactive environments (e.g. scripts without TTY), it falls back safely.
- **Network calls**: Runs `set_tags()` (`POST /api/v1/safe/computers/tags/`) and `_apply_rules()` together inside `lock_file_context`, then sends `POST /api/v1/safe/eot/`:

  ```json
  {
    "id": "[computer_id]",
    "tags": ["tag1", "tag2"]
  }
  ```

- **Outcome**: Overwrites previous tags assigned on the server. Prints confirmation status.

### Communicate Tags (`-c` / `--communicate`)

- **Trigger**: `migasfree tags -c [tag1 tag2...]`
- **Validation**: Enforces the same `prefix-value` syntax as `--set`.
- **Interactive Mode**: Same rich interactive terminal checklist as `--set` when invoked without arguments.
- **Network call**: `POST` to `/api/v1/safe/computers/tags/` overwriting the assigned tags list on the server without acquiring `lock_file_context` or applying synchronization rules locally, followed by `POST` to `/api/v1/safe/eot/`.
