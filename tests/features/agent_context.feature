Feature: Discover the packaged workflow
  Scenario: Validate the consumer examples
    Given the packaged instructions
    When every example is parsed
    Then both consumer smoke plans bind
