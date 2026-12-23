# ops-gate

![An AI agent waits at a gate that opens only for a signed approval](https://raw.githubusercontent.com/datenwissenschaften/ops-gate/main/assets/banner.webp)

**Let an AI agent fix your servers without handing it a root shell.**

An agent that runs production needs root to read logs, free a full disk or restart a stuck app. A shell or `sudo` means one bad prompt can do anything. ops-gate gives the agent a short menu instead:

- **Three classes.** Read verbs run at once. Repair verbs run within a rate limit. Approval verbs need a signed, single-use approval for that exact command on that exact server.
- **One table, two fences.** One TOML table defines every verb. The gate checks each call against it, and the sudoers rules are generated from it, so they can't drift apart.
- **Signed changes only.** The agent can propose a new table. It takes effect only once an approver signs the table merged on `main`.
- **Small enough to audit.** About 500 lines of Python, one dependency (`cryptography`).

It keeps the servers of [RetroSpeedLab](retrospeedlab.md), a game studio run by AI agents, healthy.

## Quickstart

```bash
pip install ops-gate
ops-gate sudoers verbs.toml          # the sudoers rules a verb table allows
```

On the server, the agent's SSH key may run only the gate, and every command is checked against the table:

```text
agent    → ssh maintainer-ops@main "app-logs retro-speedlab-backend 120"     # read: runs
agent    → ssh maintainer-ops@main "prune-images 96"                         # repair: at most 3 an hour
agent    → ssh maintainer-ops@main "restart retro-speedlab-maintainer"       # refused: it may not restart itself
agent    → ssh maintainer-ops@main "vacuum-journal 500M"                     # refused: needs approval
approver → signs "vacuum-journal 500M" for main, valid 14 minutes
agent    → ssh maintainer-ops@main "vacuum-journal 500M approval=…"          # runs once, then the token is spent
```

Next: [Getting started](getting-started.md) installs the gate step by step. [Concepts](concepts.md) explains the verb table, approvals, the updater and the sudoers rules. The [Reference](reference.md) lists every setting.
