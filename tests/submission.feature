Feature: Recover a durable submission after losing the reply
  Scenario: Repeat an acknowledged request after the caller disconnects
    Given a queued request whose reply was lost
    When the caller submits the same request after reopening the ledger
    Then the caller receives the original identity without a new event
