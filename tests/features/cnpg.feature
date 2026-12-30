Feature: Local PostgreSQL
  Scenario: Application isolation
    Given the pinned candidate bundle
    When Episodic and Ghillie request databases
    Then they have separate owners and managed endpoints
