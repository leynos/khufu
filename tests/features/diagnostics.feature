Feature: Safe preview diagnostics
  Scenario: A failed preview retains its exit status
    Given a preview observation with a credential
    When the failure is reported and the diagnostic stream is closed
    Then the safe observation reaches stderr without changing the outcome
