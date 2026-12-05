# ADR 010: Decoupling API Communication into MigasApiClient

## Status

Accepted

## Context

Historically, HTTP communication, payload signing (JWS), payload encryption (JWE), and endpoint path definitions were tightly coupled within `MigasFreeCommand` and `UrlRequest`. Subcommands accessed API endpoints either by invoking low-level `self.post()` / `self.get()` methods or by instantiating raw `UrlRequest` objects with manual URL formatting.

This caused several issues:
- Lack of a single source of truth for REST API endpoint routes and payload contracts.
- High barrier for unit testing and mocking API calls without mocking low-level HTTP transports.
- Tight coupling between business command orchestration and network transport details.

## Decision

We introduce a dedicated API client abstraction: `migasfree_client.api.MigasApiClient`.

1. **Dedicated API Client**: `MigasApiClient` encapsulates all client-to-server HTTP interactions, translating domain actions (such as `get_assigned_attributes()`, `get_available_tags()`, `upload_tags()`, `upload_software()`, `upload_hardware()`) into typed API calls.
2. **Transportation Delegation**: `MigasApiClient` wraps `UrlRequest`, preserving mTLS and JWS/JWE cryptographic integrity while decoupling commands from raw transport.
3. **Command Integration**: `MigasFreeCommand` instantiates and exposes `self.api = MigasApiClient(...)`, making endpoint interaction uniform across all subcommands.
4. **Compatibility**: Subcommand methods access `self.api.<method>()` instead of making ad-hoc HTTP calls.

## Consequences

### Positive
- Centralized, maintainable API catalog for server communication.
- Greatly simplified unit testing: tests can mock `MigasApiClient` directly with predictable data fixtures without touching sockets or cryptographic layers.
- Clear separation of concerns between orchestration (`MigasFreeCommand`), endpoint logic (`MigasApiClient`), and wire transport (`UrlRequest`).

### Negative
- Additional abstraction layer in the call stack between commands and HTTP transport.
