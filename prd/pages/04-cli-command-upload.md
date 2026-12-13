# CLI Command: upload

> **Namespace:** `migasfree upload`
> **Access Privilege:** **User (Authorized Packager)**
> **Scope:** Multi-platform (Linux & Windows)

---

## 1. Overview

The `upload` subcommand empowers package managers and system administrators to push custom-built packages (.deb, .rpm, .exe, .msi) or package sets directly to the Migasfree Server repository. This automates repository updates and makes new software packages immediately available for client synchronization.

---

## 2. CLI Usage Reference

```bash
migasfree upload [options]
```

### Authentication & Project Settings

| Parameter | Type | Required | Default | Description |
| :--- | :--- | :--- | :--- | :--- |
| `-u`, `--user` | `String` | No | `packager_user` from config | Username of authorized packager on the server. |
| `-p`, `--password` | `String` | No | `packager_pwd` from config | Password of authorized packager. |
| `--password-stdin` | `Flag` | No | `False` | Read password from standard input (mutually exclusive with `-p`). |
| `-j`, `--project`| `String` | No | `packager_project` from config| Project repository to upload packages to. |
| `-s`, `--store` | `String` | No | `packager_store` from config | Targeted storage group on the server. |

### Upload Targets

> [!IMPORTANT]
> The `upload` command requires **exactly one** of the following mutually exclusive target arguments:

| Parameter | Type | Required | Default | Description |
| :--- | :--- | :--- | :--- | :--- |
| `-f`, `--file` | `String` | Yes (if no dir) | `None` | Path to a single package file to upload. |
| `-r`, `--dir` | `String` | Yes (if no file) | `None` | Path to directory containing multiple package files to upload in bulk. |

---

## 3. Upload & Repository Rebuild Flow

When packages are uploaded, the client executes the following lifecycle:

```mermaid
graph TD
    Start([Execute migasfree upload]) --> Auth{All Packager Params Set?}
    Auth -- No --> PromptCreds[Prompt Missing user, password, project & store]
    PromptCreds --> GetKeys
    Auth -- Yes --> GetKeys[POST /api/v1/public/keys/packager/]
    
    GetKeys --> SendPayload{Single File or Directory?}
    
    SendPayload -- Single File --> UploadFile[POST /api/v1/safe/packages/ with file stream]
    SendPayload -- Directory --> UploadSet[POST each file under dir to /api/v1/safe/packages/set/]
    
    UploadFile -- If is_package --> RebuildRepo[POST /api/v1/safe/packages/repos/ to trigger index rebuild]
    UploadFile -- Non-package --> Finish([Exit ALL_OK])
    UploadSet --> RebuildRepo
    
    RebuildRepo --> Finish
```

### Critical Business Rules

1. **Repository Index Rebuilding**: After package files are successfully uploaded (`is_package=True` for single-file uploads, or directory/set uploads), the client posts to `/api/v1/safe/packages/repos/` to instruct the server to run repository indexing (such as `apt-ftparchive` or `createrepo`). Non-package regular files skip repository rebuilding.
2. **Streaming Upload & Atomic Directory Indexing**: Files are streamed directly from disk via `MultipartEncoder` without loading them into memory. For directory uploads (`-r`), each file is uploaded sequentially with its relative path and repository indexing (`/api/v1/safe/packages/repos/`) is triggered only once all files succeed.
