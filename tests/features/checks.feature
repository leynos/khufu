Feature: Check trust
  Scenario: A host migration requires exact review
    Given a consumer with a host migration
    When the plan omits host approval
    Then planning identifies missing host trust for alembic-upgrade
