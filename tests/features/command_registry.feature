Feature: Descriptor-driven parsing
  Scenario Outline: Parse an application smoke plan
    Given a generated parser
    When I parse plan create --app <app> --suite smoke --json
    Then the smoke plan names <app>

    Examples:
      | app      |
      | ghillie  |
      | episodic |

  Scenario: Separate wait and execution timeouts
    Given a generated parser
    When I parse run create --plan plan_7e4c --timeout 9m --wait --wait-timeout 30s
    Then the job timeout is distinct from the observer timeout

  Scenario: Refuse an undeclared alias silently
    Given a generated parser
    Then the provider alias fails without output

  Scenario: Show help without dispatch
    Given a generated parser
    Then root and nested help are available without dispatch
