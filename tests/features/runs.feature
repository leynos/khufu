Feature: Validation run decisions
  Scenario: Required executable unavailable
    Given a required application check
    When its executable is unavailable
    Then the check is blocked and validation fails with exit 8
  Scenario: Empty selector
    Given a planned workload
    When no resources match
    Then readiness is refused

  Scenario: Changed plan
    Given a frozen plan
    When the expected digest differs
    Then admission is refused
