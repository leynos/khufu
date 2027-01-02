Feature: Read application contracts without executing consumer code

  Scenario: Inspect a trapped checkout
    Given a valid application with a trapped import
    When the consumer is discovered twice
    Then the same application is returned without touching the checkout

  Scenario: Reject an escaping chart value
    Given an application referencing a sibling checkout through a symlink
    When the invalid checkout is inspected
    Then discovery reports the precise chart value
