Feature: Session key preservation
  Scenario: An existing session survives redeployment
    Given a recorded session Secret with its expected key
    When the worker requests the session Secret again
    Then the original UID is returned without creating a key
