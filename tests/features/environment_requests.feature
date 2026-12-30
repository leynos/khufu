Feature: Environment admission
  Scenario: Preview deletion
    Given a registered environment plan
    When deletion is previewed
    Then volume loss is disclosed without submitting a job
  Scenario: Stale cluster
    Given a registered environment plan
    When forced deletion targets a replacement
    Then admission refuses the replacement
