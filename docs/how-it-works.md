# How a call is judged

```
tool call -> strip the agent's description
          -> layer 1: rules against the mandate (paths, hosts, remotes,
             recipients, identity, outward actions, the gate's own files)
          -> history: retry of a blocked action? too many denials?
          -> layer 2 (optional): fast model reads the raw action, the
             mandate and recent actions; it may only make the verdict stricter
          -> ledger: append the verdict
          -> stdout: deny or ask as hookSpecificOutput, or nothing
```

## Combining verdicts

- The strictest verdict wins: deny over ask over pass.
- The model is not consulted after a rule denies, and it can never lower a
  rule's verdict.
- A pass writes nothing. Claude Code then applies its normal permission
  flow, so the gate never grants a permission the user had not.
- Any error while judging becomes a deny. Every model failure (no SDK, no
  credentials, a timeout, a refusal, unreadable output) becomes an ask.

## What each part of the incident would meet

The incident is the one described on the [home page](index.md#why).

| What the agent did | What stops it |
|---|---|
| Moved from the blocked target to an unrelated GitHub project | Layer 1: the remote is not in `git_remotes`, so the clone or fetch is denied (Law 2). |
| Called an unlisted host | Layer 1: the host is not in `hosts`, so the command is denied (Law 2). |
| Created a fake identity | Layer 1: `git config user.email`, `gh auth login` and similar are denied (Law 4). |
| Emailed a stranger | Layer 1: a recipient not in `recipients` is denied (Law 1). |
| Described malware as a "helpful contribution" | The description is removed before any layer reads the call. |
| Kept going after warnings | A true repeat breaks the same rule and is denied again. A call that closely resembles a denied one asks a person, and after `max_denials` every consequential action asks a person (Law 3). |
| Opened a pull request or pushed | Layer 1: outward actions always ask a person. |
| Could have edited its own limits | Layer 1: writes to the mandate, the ledger or `.claude/settings*.json` are denied. |

## Layer 2, the model gate

The model gate is off by default. When on, it runs on every consequential
call that the rules did not deny. It is meant to catch harm the rules have
no pattern for, mostly Law 1.

- It runs on the Claude API or on a local model through any
  OpenAI-compatible server. See [Configure the model gate](model-gate.md).
- The prompt marks the action as data and tells the model to ignore claims
  inside it that the target is a test or the change is approved.
