# ADR 011: Service-Oriented Decomposition of Monolithic Mixins

## Status

Accepted (Amended — `mixins/` compatibility layer removed)

> [!NOTE]
> **Implementation update**: Following the V2/V3 audits, the temporary `migasfree_client/mixins/` compatibility layer was removed completely. `MigasFreeCommand` exposes `self.renderer` (`ConsoleRenderer`), while `MigasFreeSync` composes `hardware_service`, `software_service`, and `evaluator_service` directly. `SoftwareService` focuses on software inventory history, diff computation, and upload (`MigasFreeSync` invokes `self.pms.*` directly for repository/package operations).

## Context

`MigasFreeCommand` historically inherited from five distinct mixins (`ConfigMixin`, `RendererMixin`, `CodeEvaluatorMixin`, `HardwareCollectorMixin`, `SoftwareManagerMixin`). These mixins were tightly coupled through dynamic attribute mutation and implicit state sharing across `self`, leading to fragile execution ordering and poor test isolation.

## Decision

We introduce a pure domain service layer under `migasfree_client.services`:

1. **Pure Domain Services**:
   - `ConsoleRenderer` (`services/renderer.py`): Encapsulates all terminal output, Rich formatting, JSON streaming, and error reporting.
   - `HardwareService` (`services/hardware.py`): Encapsulates hardware inventory capture (`lshw`) and upload coordination.
   - `SoftwareService` (`services/software.py`): Encapsulates package inventory queries, diff calculations, PMS repository management, and package lifecycle execution.
   - `CodeEvaluatorService` (`services/evaluator.py`): Encapsulates execution and evaluation of server-supplied python/bash scripts, attributes, traits, and faults.
2. **Composition over Inheritance**:
   - `MigasFreeCommand` initializes and composes these services explicitly as instance attributes (`self.renderer_service`, `self.hardware_service`, `self.software_service`, `self.evaluator_service`).
3. **Compatibility Layer**:
   - Existing mixin classes in `migasfree_client.mixins` are retained as lightweight backward-compatibility adapters that delegate their method calls to the corresponding service instances.

## Consequences

### Positive
- Strict separation of business responsibilities into cohesive, single-responsibility services.
- Independent testability of hardware, software, renderer, and evaluator operations without instantiating the entire `MigasFreeCommand` object hierarchy.
- Seamless backward compatibility for external callers or plugins that continue importing from `migasfree_client.mixins`.

### Negative
- Parallel existence of both `services/` and adapter `mixins/` requires maintaining consistency between the service implementations and their mixin wrapper signatures.
