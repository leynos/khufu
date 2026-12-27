Feature: Verify a workspace before discovering sibling applications

  Scenario: Inspect two selected siblings
    Given a workspace naming sibling applications in reverse order
    When it is inspected from an unrelated directory
    Then each application's own chart binding survives in identifier order

  Scenario: A workspace cannot relax an application boundary
    Given a workspace naming sibling applications in reverse order
    And one chart overlay points outside its checkout
    When the workspace is inspected with the exact toolchain
    Then the escaping application overlay is refused
