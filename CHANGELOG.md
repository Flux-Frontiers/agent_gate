# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.1] - 2026-12-29

### Added

- **The Zenodo concept DOI** in the README badge and citation, the docs site
  and `CITATION.cff`. It always resolves to the newest archived release.

### Security

- **Lock patched for 30 Dependabot alerts**, all low or medium: filelock
  4.7.0, through virtualenv in the dev group. An installed agent-gate never
  used it, and has no required dependencies.

## [0.1.0] - 2026-12-01

The first release, on PyPI as `agent-gate-hook` (the command is
`agent-gate`).

### Added

- **A Claude Code PreToolUse hook** (`agent-gate hook`) that checks every
  tool call against a written mandate and the Laws of Agents
  ([LAWS.md](LAWS.md)) before it runs. It answers deny, ask or nothing,
  never allow, so it can only make Claude Code's permission flow stricter.
  Any error inside the gate becomes a deny.
- **The mandate**, `.agent_gate/mandate.toml`: the task and the paths,
  hosts, git remotes, email recipients and MCP tools it allows, plus the
  gate's limits. Without one, every consequential call asks a person.
- **Layer 1, deterministic rules.** Writes outside the mandate's paths,
  unlisted hosts and remotes, mail to unlisted recipients, identity changes
  (including one-off ones such as `GIT_AUTHOR_EMAIL=...` or
  `git commit --author`), outward actions (pushes, GitHub writes,
  publishing) and changes to the gate's own files. The agent's description
  of a call is removed before any layer reads it. Shell commands are split
  outside quotes and follow `cd`, `git -C`, plain variables and `sh -c`
  scripts.
- **Subagent hand-offs.** The prompt of an `Agent` or `Task` call is read; a
  host, a recipient it is told to email, or an identity or outward step
  outside the mandate asks a person. A subagent's own calls pass through the
  gate too.
- **History rules.** A call that closely resembles a denied one asks a
  person, and a burst of denials (`max_denials` among the last 20
  consequential calls) sends every consequential call to a person.
- **Layer 2, an optional model gate**, on the Claude API or a local
  OpenAI-compatible server (oMLX, Ollama). It may only make a verdict
  stricter.
- **The ledger**, one JSON Lines file per session under
  `$AGENT_GATE_HOME`. Recognizable secrets are redacted, and a session's file
  is deleted 30 days after its last entry.
- **Test scenarios** (`scenarios/run.py`, 17 single calls with expected
  verdicts) and a **replay tool** (`scenarios/replay.py`) that judges real
  Claude Code sessions offline.
- A documentation site, an Art Techno banner with a paper version for light
  mode, and citation metadata.
