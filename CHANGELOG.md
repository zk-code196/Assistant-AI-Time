# Changelog

All notable changes to **Assistant AI Time** are documented here. Versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] - 2026-12-18

### Added

- Self-hosted web portal with e-mail verification, admin approval, and user accounts.
- Task scheduler (one-time and recurring), manual runs, run history, and stored results.
- AI chat and AI task assessment with a per-user provider/model setting.
- OpenCode CLI and Ollama CLI providers (with optional Ollama HTTP API fallback).
- Encrypted per-task secrets using a Fernet `MASTER_KEY`.
- E-mail and Signal notifications to the task owner only ("Note to Self").
- In-app Signal linking with QR code and per-user Signal profiles.
- English UI by default, Polish available in Settings.
- Podman + podman-compose deployment with PostgreSQL, API, worker, and Nginx.
- Installation helper (`scripts/install.sh`) and release packaging script (`scripts/package-release.sh`).
- GitHub Actions workflow that builds and publishes tagged release archives.

[Unreleased]: https://github.com/zk-code196/Assistant-AI-Time/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/zk-code196/Assistant-AI-Time/releases/tag/v0.1.0
