Feature: Keep creation completion scoped to a claimed environment
  Scenario: Cancellation does not transfer between matching creation plans
    Given two running creations with matching plans and caller keys
    When one creation is cancelled before completion
    Then only its peer retains readiness and inventory
