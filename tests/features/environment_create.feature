Feature: Environment creation admission
  Scenario Outline: Reject unsupported hosts before preparing submission
    Given a host with <condition> disabled
    When I check admission for environment creation
    Then admission returns exit 3 with <failure> and no creation request

    Examples:
      | condition    | failure                  |
      | IP_FORWARD   | IP_FORWARD_UNSUPPORTED   |
      | USER_MANAGER | USER_MANAGER_UNSUPPORTED |

  Scenario: Missing lingering is advisory
    Given a host with LINGERING disabled
    When I check admission for environment creation
    Then the frozen request remains available with a logout warning in doctor
