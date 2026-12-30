Feature: Local Podman identity
  Scenario Outline: A restarted runtime requires reconciliation
    Given a warm backend for <name>
    When the runtime directory is replaced
    Then only the connection fingerprint changes

    Examples:
      | name     |
      | episodic |
      | ghillie  |
