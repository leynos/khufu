Feature: Khufu import boundaries
  Scenario: Reject an outward domain dependency
    Given a domain module importing an adapter
    When its imports are checked
    Then the adapter dependency is reported

  Scenario: Keep terminal rendering isolated
    Given a terminal module importing espresso
    When its imports are checked
    Then no boundary is crossed
