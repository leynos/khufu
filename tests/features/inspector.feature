Feature: Observe jobs without owning them
  Scenario: Detach
    Given a durable job
    When the inspector detaches
    Then the job is unchanged

  Scenario: Observation failure
    Given the job query fails
    When the inspector refreshes
    Then a bounded diagnostic replaces the run list
