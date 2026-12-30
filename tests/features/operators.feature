Feature: Operator admission
  Scenario: Existing schema drift blocks a cold sibling
    Given CNPG is absent and Valkey has a different schema
    When the worker reconciles both operators
    Then neither operator is installed
