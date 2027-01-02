Feature: Check trust
  Scenario: A host migration requires exact review
    Given a consumer with a host migration
    When the plan omits host approval
    Then planning identifies missing host trust for alembic-upgrade

  Scenario: Plan the documented report
    Given the published Ghillie declaration
    When planning the documented checks
    Then one required report job uses the database binding
