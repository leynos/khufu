Feature: Khufu import boundaries
  Scenario: Reject an outward domain dependency
    Given a domain module importing an adapter
    When its imports are checked
    Then the only diagnostic is "khufu/domain/plan.py:1: domain imports khufu.adapters"

  Scenario: Keep terminal rendering isolated
    Given a terminal module importing espresso
    When its imports are checked
    Then no boundary is crossed

  Scenario: Reject a relative import in a nested initializer
    Given a nested module importing a relative adapter
    When its imports are checked
    Then the only diagnostic is "khufu/domain/jobs/__init__.py:1: domain imports khufu.adapters"

  Scenario: Detect a logging alias inside a function
    Given a domain module importing an aliased logger
    When its imports are checked
    Then the only diagnostic is "khufu/domain/plan.py:2: domain imports logging"
