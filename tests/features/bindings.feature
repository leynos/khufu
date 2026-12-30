Feature: Binding refresh
  Scenario: Secret replacement
    Given an application bound to a previous Secret
    When a new UID appears at the same version
    Then the worker writes and restarts the workload
