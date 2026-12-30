Feature: Immutable plan lookup
  Scenario: Inspect a committed plan
    Given a committed Ghillie plan
    When its scoped identifier is requested
    Then the stored projection is returned unchanged
  Scenario: Reject the wrong scope
    Given a committed Ghillie plan
    When another environment is requested
    Then no plan is disclosed
