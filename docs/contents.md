# Documentation contents

This page indexes the generated project's documentation. Browse the guides
below.

- [Unpublished 0.1.0 migration guide](v0-1-0-migration-guide.md) covers the
  discovery changes for users of development builds.

## Product definition

- [Terms of reference](terms-of-reference.md) sets out the problem Khufu
  solves, its users, scope, success criteria, constraints, and open questions.
- [Context](context.md) defines Khufu's shared domain vocabulary; read it
  before the design.
- [Khufu design](khufu-design.md) explains the architecture, contracts,
  platform bundle, agent-native protocol, durable jobs, and verification
  strategy.
- [Roadmap](roadmap.md) sequences delivery from the demonstrated baseline to
  the first consolidated release.

## Decision records

- [Decision records](adrs/) holds the accepted architectural decision records.
- [ADR 0001: Implementation home](adrs/adr-0001-implementation-home.md) records
  the code and release homes and the pin that consumers use.
- [ADR 0002: Fixed kind rootless substrate](adrs/adr-0002-fixed-kind-rootless-substrate.md)
  fixes Linux, rootless Podman, kind, kubectl, and Helm as the only stack.
- [ADR 0003: Systemd user service supervision](adrs/adr-0003-systemd-user-service-supervision.md)
  makes transient systemd user services the owners of job workers.
- [ADR 0004: Shared fixture specifications](adrs/adr-0004-shared-fixture-specifications.md)
  makes Nile Valley the owner of the digest-addressed fixture specifications.

## Project guides

- [User guide](users-guide.md) explains the planned Khufu workflow, contracts,
  jobs, reports, and constraints, and documents the repository's public build
  and test commands.
- [Developer guide](developers-guide.md) explains the contributor workflow and
  points maintainers to script automation standards.
- [Documentation style guide](documentation-style-guide.md) defines the
  spelling, structure, Markdown, and design document conventions; four-digit
  ADR and RFC filename conventions; and roadmap conventions used by this
  documentation set.

## Engineering practice

- [Complexity antipatterns and refactoring strategies](complexity-antipatterns-and-refactoring-strategies.md)
  explains cognitive complexity, the bumpy-road antipattern, and refactoring
  approaches for maintainable code.
- [Local validation of GitHub Actions with act and pytest](local-validation-of-github-actions-with-act-and-pytest.md)
  explains how to validate workflow behaviour locally before relying on remote
  Continuous Integration (CI) runs.
- [Scripting standards](scripting-standards.md) explains the preferred Python
  scripting stack, command execution patterns, and test expectations for helper
  scripts.

## Execution plans

- [Execution plans](execplans/) record approved implementation plans for
  substantial roadmap items.
- [Ratify the decisions that would otherwise force rework](execplans/1-1-ratify-early-decisions.md)
  records the four accepted ADRs, their enforcement, and the release contract.
