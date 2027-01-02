Feature: Explicit read-only targets
  Scenario: Inspect the Episodic namespace
    Given a conflicting ambient kubeconfig
    When I build a namespace query for episodic with the private target
    Then kubectl gets only the requested namespace and explicit target

  Scenario: Inspect the Ghillie release
    Given a conflicting ambient kubeconfig
    When I build a status query for ghillie with the private target
    Then Helm receives the release, namespace and explicit target

  Scenario: Reject a flag in the release name
    Given a conflicting ambient kubeconfig
    When I request status with release name --help
    Then the builder rejects the release before producing a command
