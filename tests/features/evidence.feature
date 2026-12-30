Feature: Bounded evidence
  Scenario: Redact a rendered Secret
    Given a Secret manifest with a generated credential
    When evidence is collected
    Then the public resource name survives without payload fields
