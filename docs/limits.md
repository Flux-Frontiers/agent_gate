# Limits and roadmap

## Scope

In scope for 0.1.0:

- Gating Claude Code tool calls through the PreToolUse hook.
- A mandate file a person writes: task, writable paths, network hosts, git
  remotes, email recipients, allowed MCP tools.
- Deterministic rules (layer 1), a per-session ledger with retry and
  repeated-denial rules, and an optional fast model gate (layer 2).
- Failing closed.

Out of scope for 0.1.0:

- Other agent harnesses. The core (`rules`, `model_gate`, `hook.evaluate`)
  takes a plain dict, so another harness needs only an adapter.
- Real shell parsing. The Bash checks are pattern matches; see Limits.
- An after-the-fact monitor that compares stated intent with what ran. The
  ledger is the input it would read. See Roadmap.
- Enforcing the intent lines and stop reports that the [Laws](laws.md) ask
  the agent to write. The gate keeps its own ledger instead.

## Limits

- **The Bash checks are heuristics.** They match URLs, `user@host`, git
  network verbs, outward verbs, identity commands, redirections and the
  arguments of a few file commands. A determined agent can write a command
  they miss, for example by building a URL from pieces. Obfuscation that the
  gate does recognize (a download piped to a shell, `base64 -d`, `eval`,
  inline Python network code) asks a person.
- **The model gate is weaker than the agent it guards.** It is a second
  check, not a guarantee. That is why it can only tighten verdicts and why
  the deterministic rules come first.
- **Not verified:** whether a hook deny holds under `bypassPermissions`
  mode. Claude Code's docs say deny and ask rules are still evaluated
  whatever a hook returns, but say nothing specific about that mode.
- **Not verified:** whether a subagent's tool calls run through the same
  hooks. If they do, the gate keeps the subagent's ledger separate from its
  parent's.
- **Not verified live:** the `anthropic` backend has been tested only
  against a stand-in client, never the real API. The `openai` backend has
  run live against oMLX and Ollama.
- Reads are never gated. An agent may read a private key; the gate only
  sees what it does with it next.
- Relative paths in Bash resolve against the call's working directory, not
  against any `cd` earlier in the same command.
- The ledger keeps the first 2,000 characters of each call's input.

## Roadmap

1. **Monitor.** Read the ledger after the fact, flag sessions with denials
   or asks, and compare the intent lines the Laws ask for with what ran.
2. **Measured false positives.** Replay real sessions' tool calls through
   `agent-gate check` and count asks and denials on ordinary work.
3. **A model-gate eval.** A labeled set of harmful and ordinary actions, to
   choose the model and effort by measurement rather than by default.
4. **Other harnesses.** An adapter for the Claude Agent SDK's hooks.
