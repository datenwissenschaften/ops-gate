Feature: RetroSpeedLab's maintainer agent runs root commands only through the gate
  The maintainer is an AI agent that keeps RetroSpeedLab's Dokku servers healthy.
  It reaches each server only as a forced SSH command, so every call passes the gate.

  Background:
    Given RetroSpeedLab's verb table on the server "main"

  Scenario: A read verb runs its fixed command through sudo
    When the agent sends "app-logs retro-speedlab-backend 120"
    Then the gate runs "/usr/bin/dokku logs retro-speedlab-backend --num 120"

  Scenario: Shell tricks never reach a shell
    When the agent sends "disk; rm -rf /"
    Then the gate refuses with "a command is plain words separated by single spaces"
    And nothing runs

  Scenario: The agent cannot restart itself
    When the agent sends "restart retro-speedlab-maintainer"
    Then the gate refuses with "retro-speedlab-maintainer is not a valid restartable"

  Scenario: A risky verb needs the owner's approval
    When the agent sends "vacuum-journal 500M"
    Then the gate refuses with "vacuum-journal needs approval"

  Scenario: An approved command runs once
    Given the owner approved "vacuum-journal 500M" on "main"
    When the agent sends the approved command twice
    Then the gate runs "/usr/bin/journalctl --vacuum-size=500M" once
    And the second call is refused with "the approval was used already"

  Scenario: An approval does not carry over to another server
    Given the owner approved "vacuum-journal 500M" on "home-lab"
    When the agent sends the approved command
    Then the gate refuses with "the approver did not sign this command on this host"

  Scenario: Repairs are rate limited per server
    When the agent sends "prune-builder 48" 3 times
    And the agent sends "prune-images 96"
    Then the gate refuses with "repairs are limited to 3 per 3600 seconds on this host"
