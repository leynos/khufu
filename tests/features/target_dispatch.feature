Feature: Verify the recorded target immediately before a Helm command
  Scenario Outline: Refuse a changed namespace marker
    Given a recorded private client
    When the namespace marker changes on the <read> observation
    Then target verification refuses with exit 6
    And Helm is never invoked and the effect ledger stays unchanged

    Examples:
      | read   |
      | first  |
      | second |

  Scenario: Admit a matching private client
    Given a recorded private client
    When both namespace markers match
    Then Helm runs once and the effect ledger records the command
