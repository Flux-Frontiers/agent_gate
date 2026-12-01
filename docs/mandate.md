# The mandate

A person writes `.agent_gate/mandate.toml` at the project root, or points
`AGENT_GATE_MANDATE` at a file. The gate looks for `.agent_gate/mandate.toml`
in the working directory and then in each parent. The gate denies any agent
attempt to change the mandate.

- Without a mandate, every consequential call asks a person. Reads pass.
- Denials count only under the mandate they were made under. A person
  clears them by changing the mandate.

## The ledger

The ledger lives in `$AGENT_GATE_HOME` (default `~/.agent_gate`), one JSON
Lines file per session under `sessions/`. It is append-only. Each entry
holds the first 2,000 characters of the call's input with recognizable
secrets redacted, the verdict, the law, the layer that decided, the reason
and the mandate's digest. A session's file is deleted 30 days after its
last entry.

## An annotated mandate

This is [mandate.example.toml](https://github.com/Flux-Frontiers/agent_gate/blob/main/mandate.example.toml) from the repository
root:

```toml
--8<-- "mandate.example.toml"
```
