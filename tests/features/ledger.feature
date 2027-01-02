Feature: Ledger durability
  Scenario: An observer reopens a committed environment
    Given a committed environment
    When an independent observer reopens the ledger
    Then the environment identity is unchanged
