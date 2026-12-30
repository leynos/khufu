Feature: Local feedback
  Scenario: Keep a redacted note
    Given a note referring to a validation command
    When feedback is stored and read again
    Then the note references the command without the known credential
