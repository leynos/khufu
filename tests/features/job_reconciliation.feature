Feature: Interrupted migration recovery
  Scenario: An observer cannot determine whether a migration completed
    Given a migration with a recorded intent and no outcome
    When recovery reports an ambiguous effect
    Then the job is indeterminate and cannot retry
