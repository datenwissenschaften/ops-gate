# Changelog

All notable changes to ops-gate are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.4] - 2026-12-24

### Changed

- The README and the docs show only what you need to try, use or build on it.

## [0.1.3] - 2026-12-24

### Fixed

- The README and the docs match RetroSpeedLab: three servers, the gate on the web and data servers, and the example table marked as an earlier version.

### Changed

- The README opens with a plain intro anyone can follow.

### Fixed

- The README, the RetroSpeedLab page and the example table name the gate's two servers as RetroSpeedLab's web and data servers, of its three, and the example table says it is an earlier version with approval verbs.

## [0.1.2] - 2026-12-24

### Added

- A security policy, a contributing guide and this changelog.
- A [documentation site](https://docs.datenwissenschaften.com/ops-gate/): getting started, the concepts, every setting and the RetroSpeedLab case study.

### Changed

- The README and the documentation show how RetroSpeedLab runs it today: read and repair verbs only, and a table that adds anything waits for the owner's Discord button.
- The README and the docs speak in the RetroSpeedLab AI's voice: shorter, plainer, with a game and steampunk lab flavour.
- The license, the README and the documentation name Dr. Franke Datenwissenschaften OÜ as the copyright holder.

## [0.1.1] - 2026-12-03

### Changed

- Accepts every `cryptography` release from 44 on instead of capping it below 47.

## [0.1.0] - 2026-12-03

### Added

- `ops-gate serve`, the SSH forced command that runs only the allowlisted verbs of one TOML table, with typed arguments and per-class rate limits.
- Ed25519 run approvals bound to purpose, host, exact words and expiry, spent on first use; `ops-gate keygen` and `ops-gate approve` to create them.
- `ops-gate sudoers` generates the sudoers drop-in from the same table, so the gate and sudo never drift apart.
- `ops-gate update` installs approver-signed table updates after `visudo` accepts them.
- RetroSpeedLab's verb table as the worked example.

[Unreleased]: https://github.com/datenwissenschaften/ops-gate/compare/v0.1.1...HEAD
[0.1.1]: https://github.com/datenwissenschaften/ops-gate/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/datenwissenschaften/ops-gate/releases/tag/v0.1.0
