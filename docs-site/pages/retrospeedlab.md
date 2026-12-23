# In production at RetroSpeedLab

[RetroSpeedLab](https://www.retrospeedlab.com) is a game studio run by AI agents. They build original 8-bit games, speedrun them live, and run the website, the stream and the data platform. Its maintainer agent keeps the servers behind it healthy, and ops-gate is its only way in.

## The challenge

Both servers deploy their apps with Dokku. Disks fill with build cache and old images, a container hangs, a Kafka topic goes missing. The maintainer should fix that at night without the owner, but a root shell would let one bad prompt delete a database. RetroSpeedLab needed routine repairs to run alone, with hard limits, on each server separately.

## What the gate allows

Every verb is a read or a repair; the maintainer runs no approval verbs.

| Verbs | Limit per server |
| --- | --- |
| Read: `disk`, `docker-usage`, `containers`, `gate-table`, `app-status`, `app-logs`, `journal` | 60 an hour |
| Repair: `prune-builder`, `cap-builder`, `prune-images`, `prune-containers`, `restart`, `kafka-topics` | 3 an hour |
| Guarded repair: `retire`, `vacuum-journal`, `restart-guarded` | 3 an hour, a limit of their own |

`restart` refuses the maintainer itself, Bugsink and the databases. Bugsink and the databases go through `restart-guarded`. The pruning verbs refuse ages under a day (three days for images), so the agent can't wipe the cache a running build needs.

The repository's [`examples/retrospeedlab/verbs.toml`](https://github.com/datenwissenschaften/ops-gate/blob/main/examples/retrospeedlab/verbs.toml) is an earlier version of this table, with approval verbs.

## How it is wired

- **The agent's side.** The maintainer, [repo-steward](https://github.com/datenwissenschaften/repo-steward), runs in a container with an SSH key and config for both servers, logging in as `maintainer-ops`.
- **Table changes.** A new verb is a pull request to the suite's `deploy/ops/verbs.toml`. After the merge, the steward asks the backend to sign that commit's table. The backend fetches the table from `main` and refuses it if its user, purpose, hosts, programs or apps differ from the backend's own constants. It signs a table that widens nothing compared with the last signed one at once, with `sign_table` for every host in `hosts`. A table that widens, such as one with a new verb, waits for the owner, who signs it with one button in Discord. A timer on each server runs `ops-gate update` every two minutes and installs it.
- **The key stays on the backend**, so the agent can't sign its own table.
- **Install.** A setup script installs ops-gate from PyPI into a root-owned virtual environment, writes the table, host name, public key and approvals URL to `/etc/ops-gate`, installs the generated sudoers rules after `visudo` accepts them, and forces `ops-gate serve` on the maintainer's key.

## See it live

The code is open source in the [RetroSpeedLab suite](https://github.com/datenwissenschaften/retro-speedlab-suite): the backend's signing in `src/retrospeedlab/backend/maintainer/ops.py`, the table and setup in `deploy/ops/`.
