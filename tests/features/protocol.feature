Feature: Separate result and diagnostic streams

  Scenario: Invalid request on a terminal with an explicit machine flag
    Given stdout is a terminal and stderr is a pipe
    When an unknown option precedes the JSON flag
    Then one input error reaches stderr and stdout stays empty
