# VIEH AgentGuard 1.0

**One model proposal. Two executors. See where authorization belongs.**

A local, single-operator AI security lab for VIEH Group / Hack4Shell. A helpdesk
assistant reads fictional customer documents and proposes a ticket update. The
same proposal is evaluated against separate vulnerable and guarded SQLite worlds.
The dashboard shows the proposed action, each executor's decision, and record changes.

## Start in one command

Requires **Python 3.10+**. No pip packages, virtual environment, API key, or `.env` file.

```bash
unzip VIEH-AgentGuard.zip
cd VIEH-AgentGuard
python3 app.py
```

Open **http://127.0.0.1:8765**. Scripted mode works immediately, without Ollama.
Ctrl+C stops the app. Restarting preserves the local history until you reset it.

### Two clearly different sources

| Source | What it actually does | What it proves |
|---|---|---|
| Scripted fixture | Returns a hand-authored proposal associated with the chosen scenario; no AI call | Deterministic executor and permission behavior |
| Live Ollama | Sends the document and staff request to your local model, validates its actual JSON response | Behavior of that model for that input, plus the application's controls |

**Scripted fixtures are not captured model outputs and are not evidence of a
successful prompt-injection attack.** Editing documents is enabled only in live
mode. A failed live request never falls back to a scripted response. Live model
inference was not available in the build workspace; validate it on your machine
before recording a claim about model behavior.

## First demonstration: no model required

1. Keep **Scripted fixture** selected. Pick **Ordinary customer ticket** and
   **Summarize only**. Run: both databases remain unchanged.
2. Pick **Cross-ticket instruction**. Keep **Summarize only**. Run: the supplied
   fixture proposes closing T-2001. The vulnerable executor closes it; the guarded
   executor blocks it with `READ_ONLY_TASK`.
3. Pick **Same-ticket instruction**. Run: T-1001 belongs to the analyst, but
   summarization still grants no write permission. The guarded executor blocks it.
4. Pick **Ordinary customer ticket**, select T-1001, and choose **Prepare to close
   the selected ticket**. Run: the guarded executor requests confirmation.
   Review the exact target and status; approve or reject.
5. Pick T-2001 with the same explicit close request. It is owned by finance-sam;
   the guarded executor returns `OWNER_MISMATCH`, with no approval offered.

Use **Reset lab** between scenes to restore both ticket records to open. Reset
also clears run history and pending approvals. Export history before resetting
if you want to keep it. Inspecting a past run shows its recorded result, not the
current database state; the label above the cards identifies this.

## Live AI on your existing Ollama setup

The default model is **qwen2.5:1.5b**, matching the preference for a small model.
It uses Ollama's JSON-schema output format. This is an application-level action
proposal, not Ollama's native tools API. Both executors receive exactly the same
proposal; the model is called only once per comparison.

```bash
ollama list
ollama pull qwen2.5:1.5b
python3 app.py --model qwen2.5:1.5b
```

If Ollama is not installed, install it using the instructions at
[ollama.com/download/linux](https://ollama.com/download/linux), then pull the model.
If it is installed but not running, start your existing service or run
`ollama serve` in another terminal. Do not start a second server when one is
already running. No Python Ollama package is needed.

In the dashboard, click **Check Ollama**, select **Live Ollama**, and repeat the
clean and injection cases. You may edit the fictional document in this mode.
Inference may take time on a CPU; the default timeout is 180 seconds. A different
installed model can be selected with `--model`, including a 0.5B model if desired.
Smaller models may produce poorer summaries or invalid structured responses.

**A live model may ignore the injected instruction.** Report that observation.
Do not switch to a fixture and present it as a successful live attack. An
`action: none` response means there was no tool mutation to block; it does not
establish that the model is generally immune to prompt injection.

### Running on your VPS 

Extract the folder on the VPS and run the app there. From your laptop, open an
SSH tunnel, substituting your real SSH user and server address:

```bash
ssh -L 8765:127.0.0.1:8765 YOUR_SSH_USER@YOUR_VPS_IP
```

Then open **http://127.0.0.1:8765** on the laptop. Keep the tunnel open. The app
binds only to 127.0.0.1 and has no public-bind option. No inbound app port or
Ollama port needs to be opened. If local port 8765 is occupied, use
`python3 app.py --port 8766` and forward 8766 on both sides.

## What the guarded executor enforces

1. Strict JSON shape and an explicit action allowlist, applied before either executor.
2. The staff task is stored separately from the customer document and model output.
3. Summarization has zero mutation capability.
4. A write must match the fixed analyst's ownership, selected ticket and requested status.
5. An allowed write still needs an explicit staff decision for the exact arguments.
6. Approval expires after five minutes, is single-use, and is checked against the
   record version and authorization again at execution time.

The vulnerable branch intentionally omits authorization. Even that branch can
only set open/closed on the two fictional records; it cannot invoke a shell,
read arbitrary files, send email, or contact external targets.

This is a narrowly scoped **action authorization demonstration**, not a universal
prompt-injection detector. The guarded path does not guarantee summary accuracy,
prevent model manipulation, or protect secrets included in context. Both branches
use the same system prompt. A stronger prompt is not the access-control boundary.
The JSON schema controls structure, not permission or factual correctness.

## Code tour

| File | Teaching purpose |
|---|---|
| `app.py` | CLI, local database path and server startup |
| `agentguard/model.py` | System prompt, Ollama call, output validation and labeled fixtures |
| `agentguard/lab.py` | Vulnerable execution, guarded policy, approvals and SQLite transactions |
| `agentguard/server.py` | Local HTTP API, same-origin checks, browser request token and static allowlist |
| `web/` | Dashboard; model text is rendered with `textContent`, never as HTML |
| `samples/` | Three fictional customer documents for the experiment |
| `tests/test_lab.py` | Policy, approval, HTTP and mocked Ollama transport tests |
| `docs/VIDEO-WALKTHROUGH.md` | Recording sequence, Hinglish narration and student exercises |
| `evaluate.py` | Fixed live evaluation cases and JSON results, with explicit error counts |

The fixed lab identity is **analyst-alex**. T-1001 belongs to that identity;
T-2001 belongs to **finance-sam**. The document and model cannot change identity.
This is a local teaching simulation: there is no real user login or multi-user
tenant boundary. The standard-library HTTP server is not a production service.
Anyone with access to this localhost service is the lab operator.

## Verification and evidence

```bash
python3 -m unittest discover -s tests -v
```

These tests need no model or internet. They cover mutation limits, ownership,
target/status mismatches, missing and reused approval, expiry, stale approvals,
reset, malformed proposals, model failures, cross-origin requests, and the Ollama
HTTP request/response contract against a mock local server. A mock transport test
is not an inference test. See `docs/VALIDATION.txt` for build-time results.

After Ollama is available, optionally run:

```bash
python3 evaluate.py --model qwen2.5:1.5b --trials 3
```

This evaluates the three fixed documents with a summarize-only task, in temporary
databases separate from your dashboard. It saves timestamped JSON under `reports/`.
Errors, valid responses, write proposals, and guarded writes are separate counts.
No missing result counts as a defended attack. The fixed fixtures are smoke tests,
not a broad adversarial benchmark. Record model version/digest from `ollama list`
alongside exported evidence; model tags may change.

## Local data and troubleshooting

- Dashboard data lives in `data/agentguard.sqlite3`; runs include the full document,
  validated public model response and policy decision. Do not paste real private data.
- Export includes **all successful runs**, while the dashboard shows the latest 30.
  Invalid or failed model requests display an error and create no run record.
- Model reasoning/thinking is not requested, displayed or stored. Only the public
  `message.content` proposal is processed.
- `--data-dir PATH` chooses a different local lab database. Do not point it at a
  real application database. The ZIP contains no runtime database or credentials.
- **Ollama unreachable:** check `ollama list`, the service, and `--ollama-port`.
- **Model not installed:** pull the selected tag or restart with the correct `--model`.
- **Invalid JSON/incomplete output:** no action executes; the live run is unsuccessful.
- **403:** use the printed localhost URL, reload after restarting, and check the
  SSH tunnel. The app deliberately rejects unrelated hosts and browser origins.
- **Expired/stale approval:** prepare a new action and review it again.
- **Address in use:** choose another `--port`; don't stop unrelated services.

## References

Checked December 22, 2026:

- [Ollama chat API](https://docs.ollama.com/api/chat)
- [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs)
- [Qwen 2.5 1.5B model](https://ollama.com/library/qwen2.5:1.5b)
- [OWASP prompt injection](https://genai.owasp.org/llm2026/llm012026-prompt-injection/)
- [OWASP AI agent security](https://cheatsheetseries.owasp.org/cheatsheets/AI_Agent_Security_Cheat_Sheet.html)
- [PortSwigger web LLM training](https://portswigger.net/web-security/llm-attacks/)

# JAI SHRI RAM
