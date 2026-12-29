Feature: Keep Episodic extraction checks separate from live qualification
  Scenario: Database connectivity cannot establish migration success
    Given a test database with passing connectivity and no migration
    When the extraction checks run
    Then the missing migration prevents the operation

  Scenario: Preserve a similarly named foreign database
    Given the recorded database has a replacement StatefulSet
    When the extraction cleanup runs
    Then the replacement remains untouched and cleanup is refused
