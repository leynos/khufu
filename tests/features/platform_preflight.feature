Feature: Static platform checks
  Scenario: Wildside excludes the node
    Given six chart observations including Wildside
    When the locked node is outside the Wildside range
    Then the rejection identifies Wildside and its range
