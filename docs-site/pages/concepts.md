# Concepts

The blueprint of the gate: what the agent may do, how a human signs off, and why sudo backs it up.

```text
agent ──ssh──▶ authorized_keys: command="ops-gate serve"
                 │  plain words only; verb, arguments and approval checked against verbs.toml
                 │  per-class rate limit; signed approval verified and spent
                 ▼
               sudo --non-interactive -- <the verb's fixed argv>   (sudoers generated from verbs.toml)
```

The agent never gets a shell. Its SSH key runs only `ops-gate serve`. The gate runs only the fixed commands of one table, and sudo allows only the commands generated from that table.

## The verb table

A verb has a name, a class, a rate limit, typed arguments and fixed steps. A step is an argv, never a shell line; `{name}` is replaced by that argument's value.

```toml
[verbs.app-logs]
class = "read"
limit = "reads"
about = "The last lines of one Dokku app's logs, at most 500."
arguments = ["app", "lines"]
steps = [["/usr/bin/dokku", "logs", "{app}", "--num", "{lines}"]]
```

### Classes

| Class | Runs | Verbs in the example table |
| --- | --- | --- |
| `read` | At once, within its rate limit | `disk`, `docker-usage`, `containers`, `gate-table`, `app-status`, `app-logs`, `journal` |
| `repair` | At once, within its rate limit | `prune-builder`, `prune-images`, `prune-containers`, `restart`, `kafka-topics` |
| `approval` | Only with a signed, single-use approval for these exact words on this host | `retire`, `vacuum-journal`, `restart-guarded` |

`read` and `repair` behave the same in the gate. The class tells the agent and the reviewer how much harm a verb can do, and each verb names its own limit, so repairs can get a tighter one. Verbs outside `approval` refuse an approval token, so the agent can't spend one where none is needed.

### Argument kinds

| Kind | Accepts | Matched in sudoers by |
| --- | --- | --- |
| `integer` | Up to six digits between `minimum` and `maximum` | `[0-9]+` |
| `choice` | One of `values` | A group of the `values` as alternatives |
| `app` | An app the server lists right now | `apps.pattern` |
| `restartable-app` | A listed app that is neither in `apps.never` nor in `apps.guarded` | `apps.pattern` |
| `guarded-app` | A listed app that is in `apps.guarded` | `apps.pattern` |

To check an app argument, the gate runs `apps.list` through sudo and accepts only a name it prints, skipping lines that start with `apps.header`. In the example table, `restart` takes a `restartable-app`: the maintainer can restart the backend but never itself (`never`), and Bugsink and the database only through `restart-guarded`, which needs approval.

### How the gate checks a call

`ops-gate serve` reads `SSH_ORIGINAL_COMMAND` and refuses at the first broken rule, with a reason on stderr and exit status 2:

1. At most 512 characters of plain words, `[A-Za-z0-9._:=@-]`, separated by single spaces. Quotes, pipes, semicolons and redirections never get further.
2. The first word is a verb of the table.
3. A last word starting with `approval=` is the token. An `approval` verb needs one; every other verb refuses one.
4. The verb gets exactly its declared arguments, each valid for its kind.
5. Under a lock on the state file, the approval is verified and spent, then the call counts against the verb's limit: a sliding window of `calls` per `seconds` on this host.
6. Each step runs as `sudo --non-interactive -- <argv>` for at most `step_seconds` (a timeout reports exit status 124). Output loses ANSI colours and keeps its last `output_characters`, cut at a line start.

The gate prints each step as `$ <argv>` and its output, and exits with the highest exit status of its steps. Every call goes to syslog's auth facility under `ops-gate`: `ran '<words>': exit <status>` (without the token) or `refused '<command>': <reason>`.

## Signed approvals

The approver holds an Ed25519 private key; each server has the public half in `/etc/ops-gate/approver.pub`. `ops-gate keygen` creates the pair. `ops-gate approve`, or `ops_gate.approval.sign_run` in your backend, signs one run.

### What is signed

A run approval is the last word of the command:

```text
approval=<expiry>.<nonce>.<signature>
```

`expiry` is a Unix time in seconds, `nonce` 16 random bytes as 32 hex characters, and `signature` 128 hex characters of the Ed25519 signature over these newline-joined lines:

```text
<purpose>-run
<host>
<word 1>
…
<word n>
<expiry>
<nonce>
```

The words are the command without the token. The table's `purpose` stops a signature for one deployment, or for a table update (`<purpose>-enable`), from counting as another.

### When the gate refuses it

| Refusal | Cause |
| --- | --- |
| the approval is malformed | The token does not have the shape above |
| the approval has expired or lasts too long | The expiry has passed, or lies more than `approval_seconds` ahead |
| the approver did not sign this command on this host | Forged, or signed for another host, other words or another purpose |
| the approval was used already | Its nonce is in the state file |

A spent nonce stays in the state file until its expiry, after which the approval is refused as expired anyway. Since the gate refuses approvals that last longer than `approval_seconds`, sign for a little less: RetroSpeedLab's backend signs for 840 of the allowed 900 seconds, leaving a minute for clock skew.

## The updater

The agent may propose a new table in a pull request, but a server runs only a table an approver signed. `ops-gate update`, run as root by a timer, installs it:

1. It reads `/etc/ops-gate/approvals-url` (must be `https://` and contain `{host}`), puts in the content of `/etc/ops-gate/host`, and fetches a JSON list of table approvals.
2. Each approval is checked with the `purpose` and `approval_seconds` of the **running** table, so a new table can't loosen the rules it is checked by. It must have exactly the fields `host`, `commit`, `digest`, `expiry`, `nonce`, `signature` and `table`, be for this host, be fresh, carry a valid signature and hash to its `digest`.
3. Its nonce is spent in `/var/lib/ops-updater/used.json`.
4. The new table must pass the same checks as any table. The updater stages it next to `/etc/ops-gate/verbs.toml` (mode `0640`, group: the table's `user`), writes its sudoers rules to a hidden file in `/etc/sudoers.d` (mode `0440`; sudo skips names with a dot), and runs `visudo --check` on it.
5. Only if visudo accepts, the sudoers rules replace `/etc/sudoers.d/<user>`, then the table replaces the running one, each by atomic rename. Otherwise both staged files are removed.

`ops_gate.approval.sign_table(key, purpose, host, commit, table, expiry)` returns the table approval as a JSON object. It signs these lines:

```text
<purpose>-enable
<host>
<commit>
<sha256 of the table text>
<expiry>
<nonce>
```

The updater logs to syslog under `ops-updater`: `installed the table of <commit> (<digest>)`, or `refused an approval: <reason>` before it tries the next. A failed fetch fails the run, so the timer's unit shows it. A table that changes `user` writes a new drop-in and leaves the old one; remove that by hand.

## The generated sudoers rules

`ops-gate sudoers verbs.toml` prints one rule for `apps.list` and for every distinct step. The gate is the first fence and sudo the second, so even a gate bug can't run a program outside `programs` or an argument outside its shape:

- Every step's program must be listed in `programs`, or the table is refused.
- A step without arguments gets `""`, which allows that program with no arguments at all.
- A step without placeholders is allowed with exactly its arguments.
- A step with placeholders becomes an anchored regular expression, `^…$`, over its arguments: app kinds match `apps.pattern`, integers `[0-9]+`, choices their alternatives. This needs sudo 1.9.10 or later.
- `.` and `+` in literals become `[.]` and `[+]`; `,`, `:`, `=` and `\` get a backslash. A literal with any character outside `[A-Za-z0-9/._=:@+-]` is refused, since sudoers couldn't match it exactly.

The sudoers rules are deliberately coarser than the gate: an app pattern instead of the app list, any number instead of the bounds. The example table generates:

```text
maintainer-ops ALL=(root) NOPASSWD: /usr/bin/dokku apps\:list
maintainer-ops ALL=(root) NOPASSWD: /usr/bin/df -h --local --exclude-type\=tmpfs --exclude-type\=devtmpfs --exclude-type\=overlay --exclude-type\=squashfs --exclude-type\=efivarfs
maintainer-ops ALL=(root) NOPASSWD: /usr/bin/du -xh --max-depth\=2 --threshold\=1G /var/lib /var/log
maintainer-ops ALL=(root) NOPASSWD: /usr/bin/docker system df
maintainer-ops ALL=(root) NOPASSWD: /usr/bin/docker ps --all
maintainer-ops ALL=(root) NOPASSWD: /usr/bin/sha256sum /etc/ops-gate/verbs[.]toml
maintainer-ops ALL=(root) NOPASSWD: /usr/bin/dokku ^ps\:report [a-z0-9-]+$
maintainer-ops ALL=(root) NOPASSWD: /usr/bin/dokku ^logs [a-z0-9-]+ --num [0-9]+$
maintainer-ops ALL=(root) NOPASSWD: /usr/bin/journalctl ^--unit\=(docker|containerd|nginx|ssh|cron|systemd-journald|dokku-event-listener|postgresql@16-main) --since\=-[0-9]+min --lines\=500 --no-pager --output\=short-iso$
maintainer-ops ALL=(root) NOPASSWD: /usr/bin/docker ^builder prune --all --force --filter until\=[0-9]+h$
maintainer-ops ALL=(root) NOPASSWD: /usr/bin/docker ^image prune --all --force --filter until\=[0-9]+h$
maintainer-ops ALL=(root) NOPASSWD: /usr/bin/docker ^container prune --force --filter until\=[0-9]+h$
maintainer-ops ALL=(root) NOPASSWD: /usr/bin/dokku ^ps\:restart [a-z0-9-]+$
maintainer-ops ALL=(root) NOPASSWD: /usr/bin/docker exec retro-speedlab-lakehouse[.]airflow[.]1 python -m retrospeedlab[.]lake topics src/retrospeedlab/lake/config[.]yaml
maintainer-ops ALL=(root) NOPASSWD: /usr/bin/dokku ps\:retire
maintainer-ops ALL=(root) NOPASSWD: /usr/bin/journalctl ^--vacuum-size\=(200M|500M|1G)$
```

`restart` and `restart-guarded` share one rule, `dokku ps:restart <app>`. Only the gate decides which apps each may restart, and that the second needs approval.
