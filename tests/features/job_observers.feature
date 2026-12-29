Feature: Observe and retain a durable job
  Scenario: Waiting and cancellation remain separate choices
    Given a queued job with a durable identity
    When its observer reaches the wait deadline
    Then the job still reports queued
    When the user explicitly cancels that job
    Then the job reports cancelled and the waiter reports failure
    And pruning requires an exact selection
