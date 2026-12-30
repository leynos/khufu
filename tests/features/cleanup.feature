Feature: Inventory cleanup
  Scenario: Unrecognized replacement
    Given a replacement outside the recorded inventory
    When forced cleanup is requested
    Then the replacement is reported and untouched

  Scenario: Retain on failure
    Given a failed disposable run
    When default cleanup is requested
    Then the environment is retained
