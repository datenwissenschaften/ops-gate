# ops-gate

![An AI agent waits at a gate that opens only for a signed approval](https://raw.githubusercontent.com/datenwissenschaften/ops-gate/main/assets/banner.webp)

[![CI](https://github.com/datenwissenschaften/ops-gate/actions/workflows/ci.yml/badge.svg)](https://github.com/datenwissenschaften/ops-gate/actions/workflows/ci.yml) [![Docs](https://github.com/datenwissenschaften/ops-gate/actions/workflows/docs.yml/badge.svg)](https://docs.datenwissenschaften.com/ops-gate/) [![PyPI](https://img.shields.io/pypi/v/ops-gate.svg)](https://pypi.org/project/ops-gate/) ![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg) [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Let an AI agent fix your servers without handing it a root shell.**

An agent that runs production needs root for real work: read logs, free a full disk, restart a stuck app. Giving it `sudo` or a shell means one bad prompt can do anything. `ops-gate` gives the agent a short menu instead:

- **Read** verbs run at once, **repair** verbs run within a rate limit, and **approval** verbs run only with a human's signed, single-use approval for that exact command on that exact server.
- One TOML table defines every verb. The gate checks each call against it, and the sudoers rules are generated from the same table, so the two can never drift apart.
- The agent can propose a new table, but it only takes effect once an approver signs the table that is merged on `main`.
- It's about 500 lines of Python with one dependency (`cryptography`), so it can be audited in an afternoon.

The [documentation](https://docs.datenwissenschaften.com/ops-gate/) covers getting started, the verb table, signed approvals,
the updater, the generated sudoers rules, every setting and the RetroSpeedLab case study.

## Used in production by RetroSpeedLab

[RetroSpeedLab](https://www.retrospeedlab.com) is a game studio run by AI agents ([suite](https://github.com/datenwissenschaften/retro-speedlab-suite)). Its maintainer agent keeps two Dokku servers healthy through `ops-gate`, and every example here is its real table ([`examples/retrospeedlab/verbs.toml`](examples/retrospeedlab/verbs.toml)):

```text
agent  → ssh maintainer-ops@main "app-logs retro-speedlab-backend 120"     # read: runs
agent  → ssh maintainer-ops@main "prune-images 96"                         # repair: at most 3 an hour
agent  → ssh maintainer-ops@main "restart retro-speedlab-maintainer"       # refused: it may not restart itself
agent  → ssh maintainer-ops@main "vacuum-journal 500M"                     # refused: needs approval
owner  → approves in the maintainer's console; the backend signs "vacuum-journal 500M" for main, valid 14 minutes
agent  → ssh maintainer-ops@main "vacuum-journal 500M approval=…"          # runs once, then the token is spent
```

ops-gate only verifies signed approvals; whoever holds the approver's key decides how a human approves. RetroSpeedLab's maintainer is [repo-steward](https://github.com/datenwissenschaften/repo-steward) 0.2.0: *Approve* in its web console opens the backend's own decision page, which signs the owner in with Discord, checks the user id and only then signs the command. The key stays on the backend, so the agent cannot approve its own commands.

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

An approval is an Ed25519 signature over the purpose, host, exact words, expiry and nonce. The gate refuses it if it is forged, expired, valid for too long, for another host, for different words, or already used.

## Quickstart

```bash
sudo python3 -m venv /opt/ops-gate && sudo /opt/ops-gate/bin/pip install ops-gate
sudo ln -s /opt/ops-gate/bin/ops-gate /usr/local/bin/ops-gate

ops-gate keygen approver.key                        # keep the private key with your approver; prints the public key
ops-gate sudoers verbs.toml | sudo tee /etc/sudoers.d/maintainer-ops && sudo visudo --check
# /etc/ops-gate/{verbs.toml,host,approver.pub}; the agent's key in ~maintainer-ops/.ssh/authorized_keys:
#   restrict,command="/usr/local/bin/ops-gate serve" ssh-ed25519 AAAA…

ops-gate approve --key approver.key --table verbs.toml --host main vacuum-journal 500M
```

Your backend signs approvals in code with `ops_gate.approval.sign_run(key, purpose, host, words, expiry)`. Signed table updates are pulled by `ops-gate update` (a systemd timer) from `/etc/ops-gate/approvals-url`, checked against the sudoers rules with `visudo`, then installed.

## Development

The checks and conventions are in [CONTRIBUTING.md](CONTRIBUTING.md), changes in [CHANGELOG.md](CHANGELOG.md), and how to report a vulnerability in [SECURITY.md](SECURITY.md).

The acceptance scenarios in [`tests/features/gate.feature`](tests/features/gate.feature) describe the gate's behaviour in plain language.

MIT © Dr. Franke Datenwissenschaften OÜ. Built by [Dr. Franke Datenwissenschaften](https://www.datenwissenschaften.com): AI agents and data platforms that run in production.
