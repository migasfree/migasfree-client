# API Inventory

This document maps all the API endpoints utilized by `migasfree-client` to communicate with the Migasfree Server, detailed by their respective modules and functionality.

---

## 1. Authentication & Security

All communications with endpoints located under the `/api/v1/safe/` namespace require mutual TLS (**mTLS**) authentication and **JWS + JWE** wrapped payloads (`safe=True`). `MigasApiClient.call()` defaults to `POST` unless `method='GET'` is specified.

| Path | Method | Access Type | Description |
| :--- | :--- | :--- | :--- |
| `/api/v1/public/server/info/` | `POST` | Public | Retrieves server version, supported encryption standards, and status information. |
| `/api/v1/public/keys/project/` | `POST` | Public | Initiates registration and fetches cryptographic keys (`server.pub` and `<project>.pri`) for a project. |
| `/api/v1/public/keys/repositories/` | `GET` | Public | Obtains the public keys of active package repositories to verify signature integrity. |
| `/api/v1/public/keys/packager/` | `POST` | Public | Retrieves authorized packager signing keys. |
| `/manager/v1/public/ca` | `GET` | Public | Downloads the server CA certificate (`ca.pem`) for mTLS bootstrap. |
| `/manager/v1/public/mtls/computer-tokens` | `POST` | Public | Requests a one-time mTLS enrollment token using admin credentials. |
| `/manager/v1/public/mtls/computer-certificates` | `POST` | Public | Exchanges an enrollment token for a PKCS#12 client certificate bundle. |

---

## 2. Core Computer Management

| Path | Method | Access Type | Description |
| :--- | :--- | :--- | :--- |
| `/api/v1/safe/computers/id/` | `POST` | mTLS + JWS/JWE | Returns the unique server-assigned computer ID matching the client's UUID and Name. |
| `/api/v1/safe/computers/` | `POST` | mTLS + JWS/JWE | Enrolls a new computer into the system with its hardware UUID, computer name, and IP address. |
| `/api/v1/safe/computers/label/` | `POST` | mTLS + JWS/JWE | Retrieves support desk identification info (label layout) for terminal printing. |
| `/api/v1/safe/computers/info/` | `POST` | mTLS + JWS/JWE | Retrieves comprehensive computer metadata and system telemetry (CPU, RAM, status, network). |
| `/api/v1/safe/computers/attributes/assigned/` | `POST` | mTLS + JWS/JWE | Retrieves organizational attributes assigned to the computer. |
| `/api/v1/safe/computers/attributes/cid/` | `POST` | mTLS + JWS/JWE | Retrieves the computer identity (CID) attribute. |
| `/api/v1/safe/eot/` | `POST` | mTLS + JWS/JWE | Signals "End of Transmission" to finalize the CLI session. |

---

## 3. Synchronization & Inventory Uploads

| Path | Method | Access Type | Description |
| :--- | :--- | :--- | :--- |
| `/api/v1/safe/computers/properties/` | `POST` | mTLS + JWS/JWE | Fetches dynamic properties and attribute evaluation rules for the system. |
| `/api/v1/safe/computers/faults/definitions/` | `POST` | mTLS + JWS/JWE | Fetches definitions of system faults to check against local parameters. |
| `/api/v1/safe/computers/repositories/` | `POST` | mTLS + JWS/JWE | Fetches lists of package repositories assigned to the computer's profile. |
| `/api/v1/safe/computers/packages/mandatory/` | `POST` | mTLS + JWS/JWE | Fetches packages defined as mandatory for installation/upgrade. |
| `/api/v1/safe/computers/devices/` | `POST` | mTLS + JWS/JWE | Fetches logical peripheral allocations (assigned printers and drivers). |
| `/api/v1/safe/computers/hardware/required/` | `POST` | mTLS + JWS/JWE | Queries whether a hardware inventory upload is required from the client. |
| `/api/v1/safe/computers/traits/` | `POST` | mTLS + JWS/JWE | Downloads system traits (configuration states, tags, and custom groups). |
| `/api/v1/safe/computers/errors/` | `POST` | mTLS + JWS/JWE | Uploads local execution errors and stderr dumps from previous runs. |
| `/api/v1/safe/computers/hardware/` | `POST` | mTLS + JWS/JWE | Uploads detailed local hardware inventory gathered by `lshw` / WMI. |
| `/api/v1/safe/computers/attributes/` | `POST` | mTLS + JWS/JWE | Uploads evaluated key-value system attributes. |
| `/api/v1/safe/computers/faults/` | `POST` | mTLS + JWS/JWE | Uploads evaluated system faults. |
| `/api/v1/safe/computers/software/` | `POST` | mTLS + JWS/JWE | Uploads a comprehensive list of installed packages on the machine. |
| `/api/v1/safe/computers/devices/changes/` | `POST` | mTLS + JWS/JWE | Uploads status changes or installation failures of printers. |
| `/api/v1/safe/synchronizations/` | `POST` | mTLS + JWS/JWE | Logs start and end timestamps, consumer version, and PMS success status of a sync. |
| `/manager/v1/public/synchronizations/availability/` | `POST` | Public | Checks if the synchronization queue is full to prevent server saturation. |

---

## 4. Tags, Catalog, Devices & Custom Packaging

| Path | Method | Access Type | Description |
| :--- | :--- | :--- | :--- |
| `/api/v1/safe/computers/tags/assigned/` | `POST` | mTLS + JWS/JWE | Fetches list of tags currently assigned to the computer. |
| `/api/v1/safe/computers/tags/available/` | `POST` | mTLS + JWS/JWE | Fetches list of tags available for self-assignment. |
| `/api/v1/safe/computers/tags/` | `POST` | mTLS + JWS/JWE | Submits custom self-assigned tags to the server. |
| `/api/v1/safe/catalog/categories/` | `POST` | mTLS + JWS/JWE | Fetches available software catalog categories. |
| `/api/v1/safe/catalog/apps/available/` | `POST` | mTLS + JWS/JWE | Fetches catalog applications available for the computer. |
| `/api/v1/safe/devices/devices/available/` | `POST` | mTLS + JWS/JWE | Fetches unassigned physical devices available to the computer. |
| `/api/v1/safe/devices/logical/available/` | `POST` | mTLS + JWS/JWE | Fetches available logical device relations. |
| `/api/v1/safe/devices/capabilities/` | `POST` | mTLS + JWS/JWE | Fetches device capability metadata. |
| `/api/v1/safe/devices/logical/assign/` | `POST` | mTLS + JWS/JWE | Assigns or unassigns a logical device on the computer. |
| `/api/v1/safe/devices/logical/set-default/` | `POST` | mTLS + JWS/JWE | Sets or clears the default logical device for the computer. |
| `/api/v1/safe/packages/` | `POST` | Packager Auth | Uploads a package file (.deb, .rpm, .exe) to a project. |
| `/api/v1/safe/packages/set/` | `POST` | Packager Auth | Registers and uploads a complete package set. |
| `/api/v1/safe/packages/repos/` | `POST` | Packager Auth | Instructs server to rebuild the repository indexes. |
