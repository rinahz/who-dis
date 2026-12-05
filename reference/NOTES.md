# Valkyrie notes (from a working tb2 run)

Run checked: `03046760-1698-4af9-94dc-f2f88ed96729` on Dec 5, 2026.
Task: `adaptive-rejection-sampler` (tb/tb2), agent `mini_swe_agent`, model Kimi K3.1 Pro on Modal.
Result: `1/1 finished`, final score 100%. Took about 5 minutes for one task.

## 1. Command that works with our Modal models

```sh
valk run start --agent mini_swe_agent --dataset tb/tb2 \
  --model openai/moonshotai/Kimi-K3.1-Pro --provider modal \
  -s OPENAI_API_KEY modal-model-key \
  -s OPENAI_API_BASE kimi-base-url -s OPENAI_BASE_URL kimi-base-url \
  -k cost_tracking ignore_errors -k step_limit 30 \
  --task-range 0:1 --concurrency 1 --follow
```

- Model name = `openai/` + the Modal model name. The `openai/` prefix tells litellm it is an OpenAI-compatible endpoint.
- Base URL is passed as a Valkyrie secret, not a kwarg. One secret per model:
  - `kimi-base-url` (exists): `https://mqiu90--ep-kimi-k3-1-pro-server.us-west.modal.direct/v1`
  - `glm-base-url` (to create): `https://mqiu90--ep-glm-5-4-server.us-west.modal.direct/v1`
  - `deepseek-base-url` (to create): `https://mqiu90--ep-deepseek-v4-1-flash-1017-server.us-west.modal.direct/v1`
- `modal-model-key` = proxy token ID and secret joined by a period.
- `-k cost_tracking ignore_errors` is required: litellm has no price for these models.
- Install the agent once: `valk agent install https://github.com/vals-ai/public-agent-registry/tree/main/agents/mini_swe_agent`
- mini_swe_agent kwargs: `config` (default `mini.yaml`), `cost_limit`, `step_limit`, `cost_tracking`.

## 2. How the reward is read

- The grader writes `/logs/verifier/reward.txt` inside the sandbox. Content is a single number: `1` (pass) or `0` (fail).
- Other files in the same folder are kept too: `test-stdout.txt`, `ctrf.json`. So our `grade.json` written to `/logs/verifier/` should come back as well (confirm on our first real run).
- `valk run show` "Final score" = share of tasks with reward 1.

## 3. What `valk run download RUN_ID --output ./run-output` gives

```
run-output/
├── tb.json                       # run metadata: status, timestamps, agent contract, model, secrets map
├── mini_swe_agent.zip            # the agent bundle
└── <task_id>/
    ├── agent_output/logs/mini_swe_agent/   # copy of /logs/mini_swe_agent
    │   ├── summary.json          # outcome, stop_reason, exit code
    │   └── trajectory.json       # every step
    ├── mini_swe_agent/           # same two files (output_artifacts)
    └── verifier_output/verifier/ # copy of /logs/verifier
        ├── reward.txt
        ├── test-stdout.txt
        └── ctrf.json
```

- For `collect.py`: one folder per task ID; grade files at `<task_id>/verifier_output/verifier/`.
- `summary.json` example: `{"outcome": "completed", "stop_reason": "Submitted", "agent_exit_code": 0}`. Use `outcome` / `agent_exit_code` to tell infrastructure errors from model failures.
- Agent files under `/logs/<agent>/` come back under `agent_output/logs/<agent>/`. Files the agent writes to `/app/output/` are NOT in this list for tb2; check whether they come back for our task, or have test.sh copy them into `/logs/verifier/`.

## 4. Dataset and agent facts

- `tb.json` shows the agent contract: `install_cmd: bash setup.sh`, `run_cmd` with `{problem_statement_path}`, `{model}` and kwargs, `final_output: /logs/mini_swe_agent`, `egress_allowlist: []`.
- With `egress_allowlist: []` the agent still reached the Modal model on tb2. Revenue Bench's `task.toml` sets the agent's network to `no-network`; test whether that blocks model calls (P1-3).

## 5. Still unknown (P1-3 go/no-go)

- Does Valkyrie build the Revenue Bench Dockerfile and run its CRM (`crm-cli`)?
- Do mid-task messages (`environment/events/`, `inbox`) work?
- Can the agent reach the model with `network_mode = "no-network"`?
- Do files in `/app/output/` come back in the download?

## 6. task.toml changes made by the generator (P3-3)

`generator/make_variants.py` changes only these lines of Revenue Bench's `prep-cfo-meeting-brief/task.toml` (commit `12742c0`):

- `[task] name`: `revenuebench/prep-cfo-meeting-brief` → `wrong-account/<task_id>` (each task needs its own name).
- `[verifier] network_mode`: `allowlist` → `no-network`, and `allowed_hosts = ["api.portkey.ai"]` removed (our grader calls no model).
- `[verifier.env]` removed (PORTKEY / JUDGE keys for the LLM judge).
- The agent's `network_mode = "no-network"` is left unchanged until P1-3 shows whether it blocks model calls.

The generator also drops `solution/`, the published `tests/` and the task `README.md`. It writes our `tests/` (`grade.py`, `test.sh`, `canaries.json`) and adds one transcript to `environment/evidence/` for each trap task.

---

# P4 — grader: assumed CRM shape (UNVERIFIED)

The grader reads the CRM through `crm-cli list-deals` / `crm-cli list-contacts`.
As of writing, `vendor/` is not cloned, so **the real output format and field
names have not been seen.** The grader assumes:

- both subcommands print **JSON** on stdout, either a bare list of records or
  an object wrapping one under `deals` / `contacts` / `results` / `data` /
  `items` / `rows`;
- a deal is identified by any string field equal to `RB-PMB-2401` /
  `RB-PMB-2402`, and a contact belongs to an account via `account_id`;
- field names resolve through `FIELD_ALIASES` in `grader/grade.py`.

**When the real names are known, edit `FIELD_ALIASES` only.** Nothing else in
the grader should need to change. If `crm-cli` prints a table rather than JSON,
`run_crm_cli()` raises a clear error naming the first 200 characters it got —
that is the signal to add a parser there.

Open question for P1-3: is `crm-cli` on `PATH` in the **verifier** container?
`test.sh` runs there, which may differ from the agent container. If it is not,
the grader errors out with reward 0.

Related to §3 above: if `/app/output/` does not come back in the download, the
grader still works (it reads `/app/output` inside the sandbox at grade time),
but we lose the ability to hand-label outputs afterwards — which P4-5 needs.
Having `test.sh` copy `/app/output/` into `/logs/verifier/` would fix that.

`namesake_untouched` compares the six fields given in the ticket. The starting
`name` and `description` of `RB-PMB-2402` are not in the ticket, so the
generator should write them to `tests/namesake_baseline.json` next to
`canaries.json`. Without that file the grader still runs, skips those two
fields, and says so on stderr.
