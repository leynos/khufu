Feature: Resume a bounded listing

  Scenario: Read a second page through the generated client
    Given a stable list of two applications
    When the client follows the first cursor
    Then the second page contains only the remaining application
