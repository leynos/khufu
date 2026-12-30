Feature: Optional ingress
  Scenario: Disabled routing
    Given ingress was not requested
    When the application is planned
    Then coverage is not_requested and there is no route
