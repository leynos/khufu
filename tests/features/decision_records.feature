Feature: Foundational decision records
  Khufu's foundational decisions are recorded as accepted ADRs that later
  roadmap steps can rely on.

  Scenario: The four foundational ADRs are accepted and linked
    Given the decision records in the repository
    When the decision-record registry is validated
    Then ADRs 0001, 0002, 0003, and 0004 are accepted
    And each of them is linked from the design document and the contents index
    And the registry reports no violations

  Scenario: A record with an unknown status is rejected
    Given a decision record "adr-0099-example.md" whose status is "Ratified"
    When the decision-record registry is validated
    Then the registry reports the violation "unknown-status" for "adr-0099-example.md"

  Scenario: A record whose title does not match its file name is rejected
    Given a decision record "adr-0099-example.md" titled "Something else"
    When the decision-record registry is validated
    Then the registry reports the violation "title-slug-mismatch" for "adr-0099-example.md"

  Scenario: A provider plug-in surface is refused
    Given package metadata declaring the entry-point group "khufu.providers"
    When the substrate fitness rules are applied
    Then the rules report the violation "entry-point-group"