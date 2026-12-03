# Contributing

Issues and pull requests are welcome.

## Checks

Run the checks CI runs before you open a pull request:

```bash
uv sync --locked
uv run --locked ruff check
uv run --locked ruff format --check
uv run --locked mypy
uv run --locked pytest --cov --cov-report=term-missing
gitleaks dir . --redact
```

## Conventions

ops-gate follows [Kanso](https://github.com/datenwissenschaften/kanso):

- Small pull requests, one change each.
- Tests first: describe the behaviour as a Gherkin scenario in [`tests/features`](tests/features), watch it fail, make it pass, then refactor.
- [Conventional Commits](https://www.conventionalcommits.org/), for example `feat: a verb argument type` or `fix(approval): …`.
- Note user-facing changes in [CHANGELOG.md](CHANGELOG.md) under Unreleased.
