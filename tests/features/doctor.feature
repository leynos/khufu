Feature: Installed doctor safety
  Scenario: Cold and remote checks
    Given a freshly installed Khufu wheel
    When doctor checks cold and remote homes
    Then both refusals are bounded and leave no state
