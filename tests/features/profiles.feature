Feature: Host preferences
  Scenario: Override a budget temporarily
    Given an Episodic profile with two CPUs
    When the environment requests three CPUs and a flag requests four
    Then removing each override restores the previous layer

  Scenario: Preserve unrelated settings
    Given an Episodic profile with two CPUs
    When Ghillie changes its deadline
    Then both names are listed and removing Episodic preserves Ghillie

  Scenario: Refuse credentials
    Given a generated credential
    When the credential is offered as a delivery setting
    Then no profile file exists
