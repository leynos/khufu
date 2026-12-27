Feature: Read-only discovery
  Scenario: Inspect two mapped checkouts
    Given two inert checkouts with trapped imports and hooks
    When I page through the installed command surface
    Then each public application appears once without executing consumer code
