Feature: In-cluster checks
  Scenario: Existing key
    Given a key already exists
    When the cache probe runs
    Then the probe refuses without deleting the key
