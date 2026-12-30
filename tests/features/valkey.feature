Feature: Valkey topology
  Scenario: Declared clustered client
    Given the single-primary fixture
    When a clustered client requests Valkey
    Then the topology is unsupported
