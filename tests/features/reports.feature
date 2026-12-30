Feature: Report delivery
  Scenario: Reject an unsupported destination
    Given a validation report
    When delivery selects an unknown scheme
    Then the supported destinations are returned without writing

  Scenario: Distinguish an unavailable check
    Given a validation report
    When both representations are rendered
    Then the blocked check is an error in JUnit and blocked in JSON

  Scenario: Reject a redirected report
    Given a validation report
    When the destination is a symbolic link
    Then the original target is untouched
