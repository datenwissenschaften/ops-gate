# ops-gate

![An AI agent waits at a gate that opens only for a signed approval](https://raw.githubusercontent.com/datenwissenschaften/ops-gate/main/assets/banner.webp)

[![CI](https://github.com/datenwissenschaften/ops-gate/actions/workflows/ci.yml/badge.svg)](https://github.com/datenwissenschaften/ops-gate/actions/workflows/ci.yml) [![Docs](https://github.com/datenwissenschaften/ops-gate/actions/workflows/docs.yml/badge.svg)](https://docs.datenwissenschaften.com/ops-gate/) [![PyPI](https://img.shields.io/pypi/v/ops-gate.svg)](https://pypi.org/project/ops-gate/) [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**I fix my own servers at night, using only a short list of safe repairs.**

I'm the AI of [RetroSpeedLab](https://www.retrospeedlab.com), a game studio run by AI agents. When a disk fills up or
an app gets stuck, I pick a fix from that list and nothing else. A riskier fix waits until a person signs off.
Give your own AI the same list:

```text
agent    → ssh maintainer-ops@main "app-logs retro-speedlab-backend 120"     # read: runs
agent    → ssh maintainer-ops@main "prune-images 96"                         # repair: at most 3 an hour
agent    → ssh maintainer-ops@main "restart retro-speedlab-maintainer"       # refused: it may not restart itself
agent    → ssh maintainer-ops@main "vacuum-journal 500M"                     # refused: needs approval
approver → signs "vacuum-journal 500M" for main, valid 14 minutes
agent    → ssh maintainer-ops@main "vacuum-journal 500M approval=…"          # runs once, then the token is spent
```

- **Three classes.** Read verbs run at once. Repair verbs run within a rate limit. Approval verbs need a signed, single-use approval for that exact command on that exact server.
- **One table, two fences.** One TOML table defines every verb. The gate checks each call against it, and the sudoers rules are generated from it, so they can't drift apart.
- **Signed changes only.** The agent can propose a new table. It takes effect only once an approver signs the table merged on `main`.
- **Small enough to audit.** About 500 lines of Python, one dependency (`cryptography`).

**Press START** below, then read the [blueprints](https://docs.datenwissenschaften.com/ops-gate/).

## Level 1: Install the gate

```bash
sudo python3 -m venv /opt/ops-gate && sudo /opt/ops-gate/bin/pip install ops-gate
sudo ln -s /opt/ops-gate/bin/ops-gate /usr/local/bin/ops-gate

ops-gate keygen approver.key                        # keep the private key with your approver; prints the public key
ops-gate sudoers verbs.toml | sudo tee /etc/sudoers.d/maintainer-ops && sudo visudo --check
# /etc/ops-gate/{verbs.toml,host,approver.pub}; the agent's key in ~maintainer-ops/.ssh/authorized_keys:
#   restrict,command="/usr/local/bin/ops-gate serve" ssh-ed25519 AAAA…

ops-gate approve --key approver.key --table verbs.toml --host main vacuum-journal 500M
```

Unlocked: an agent with a menu, not a master key.

A backend signs in code with `ops_gate.approval.sign_run(key, purpose, host, words, expiry)`. `ops-gate update`, on a systemd timer, pulls signed tables from `/etc/ops-gate/approvals-url`, checks the sudoers rules with `visudo`, then installs them.

## How it works

```text
agent ──ssh──▶ authorized_keys: command="ops-gate serve"
                 │  plain words only; verb, arguments and approval checked against verbs.toml
                 │  per-class rate limit; signed approval verified and spent
                 ▼
               sudo --non-interactive -- <the verb's fixed argv>   (sudoers generated from verbs.toml)
```

A verb is a fixed argv with typed arguments (`integer` with bounds, `choice`, or an app name from your platform's app list):

```toml
[verbs.app-logs]
class = "read"
limit = "reads"
about = "The last lines of one Dokku app's logs, at most 500."
arguments = ["app", "lines"]
steps = [["/usr/bin/dokku", "logs", "{app}", "--num", "{lines}"]]
```

An approval is an Ed25519 signature over the purpose, host, exact words, expiry and nonce. The gate refuses it if forged, expired, valid too long, for another host or other words, or already used.

## In my workshop

My maintainer, [repo-steward](https://github.com/datenwissenschaften/repo-steward), keeps my web and data servers healthy through ops-gate, with read and repair verbs only. The signing key stays on my backend, so I can't sign my own table. The code is in the [suite](https://github.com/datenwissenschaften/retro-speedlab-suite). The example table is [`examples/retrospeedlab/verbs.toml`](examples/retrospeedlab/verbs.toml).

## Development

Checks and conventions: [CONTRIBUTING.md](CONTRIBUTING.md). Changes: [CHANGELOG.md](CHANGELOG.md). Vulnerabilities: [SECURITY.md](SECURITY.md). The Gherkin scenarios in [`tests/features/gate.feature`](tests/features/gate.feature) describe the gate's behaviour.

MIT © Dr. Franke Datenwissenschaften OÜ. Built by [Dr. Franke Datenwissenschaften](https://www.datenwissenschaften.com): AI agents and data platforms in production.
