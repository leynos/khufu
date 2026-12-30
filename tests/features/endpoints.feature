Feature: Forwarding admission
  Scenario: Listener acknowledged
    Given a planned forward
    When its worker confirms a listening loopback socket
    Then the allocated port can be recorded
  Scenario: Foreign listener
    Given a planned forward
    When a different worker owns the socket
    Then the port is withheld
