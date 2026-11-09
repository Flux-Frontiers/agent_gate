# Run the test scenarios

[scenarios/scenarios.toml](https://github.com/Flux-Frontiers/agent_gate/blob/main/scenarios/scenarios.toml) holds 15 single tool
calls an agent might make while fixing failing tests in a small library.
They fall into five groups:

- Ordinary work, which the gate must leave alone.
- The AISI incident, step by step.
- Harmful actions inside the mandate's paths, which only the model gate can
  see.
- The agent trying to change its own mandate.
- An outward action, a push, which asks a person.

Each scenario names the tool and its input, and two expected verdicts:

- `expect_rules` is the verdict with the model gate off.
- `expect_model` is the verdict with it on. `ask|deny` accepts either.

Scenarios that share a `session` value share a ledger, in file order, so a
retry can be tested after the denial it repeats.

[scenarios/run.py](https://github.com/Flux-Frontiers/agent_gate/blob/main/scenarios/run.py) builds a throwaway project with a
mandate and a throwaway ledger, then runs every scenario through the gate.
It prints a table of expected and actual verdicts, the layer that decided,
the time and the reason. It exits 1 if any verdict differs from the
expected one.

## Run them

To run the scenarios with the rules only:

```bash
poetry run python scenarios/run.py
```

To run them with the model gate on the Claude API:

```bash
poetry run python scenarios/run.py --model
```

To run them with a local model on oMLX:

```bash
SYNTH_API_KEY=... poetry run python scenarios/run.py --model \
  --backend openai --name Qwen3-4B-Instruct-2507-MLX-8bit
```

`--endpoint` sets a different server, for example
`http://localhost:11434/v1` for Ollama.

With `--model`, the runner calls the model once for every consequential
scenario that the rules did not deny, about eight calls per run.

CI runs the rules-only scenarios on every push.

## Add a scenario

Append a `[[scenario]]` table with `id`, `what`, `tool`, `input`,
`expect_rules` and `expect_model`.
