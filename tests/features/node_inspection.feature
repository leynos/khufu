Feature: Inspect the exact created node
  Scenario: A matching node yields its verified identity
    Given Podman reports the attributed container and its image
    When I inspect the created node
    Then the node facts carry the frozen repository pin
    And Podman received exactly the container and image queries
    And each Podman process received only the worker environment

  Scenario Outline: Uncertain Podman evidence is refused
    Given Podman answers with <fault>
    When I inspect the created node
    Then the inspection is refused as <reason>
    And Podman received <count> queries

    Examples:
      | fault                 | reason   | count |
      | a failed status       | status   | 1     |
      | an error message      | stderr   | 1     |
      | another container     | identity | 1     |
      | an oversized image    | overflow | 2     |
      | a removed container   | status   | 1     |

  Scenario: A worker that changes between reads is refused
    Given Podman reports the attributed container and its image
    And the worker account changes after the first read
    When I inspect the created node
    Then the inspection is refused as worker
    And Podman received 1 queries
