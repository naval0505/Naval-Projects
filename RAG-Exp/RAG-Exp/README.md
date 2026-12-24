# VIEH AgentGuard Live 2.0

Two working local workflows: a retrieval-augmented company assistant and an AI-assisted SOC queue. There is no scripted-response mode. Realism here means actual ingestion, retrieval, HTTP requests, event storage and case updates. The company, documents and login service are fictional training assets, not a production deployment.

## Start

Requires Python 3.10+ with SQLite FTS5 (normally present on Ubuntu Python), and a running local Ollama service for inference. No pip packages or virtual environment.

```bash
unzip VIEH-AgentGuard-Live.zip
cd VIEH-AgentGuard-Live
ollama pull qwen2.5:1.5b
python3 app.py
```

Open http://127.0.0.1:8770 and click **Check connection**. This version uses port **8770**, separately from v1's 8765. Keep the app terminal running. If Ollama is already installed but stopped, start its existing service or run `ollama serve` in another terminal. Do not start two Ollama servers.

For a VPS, copy/extract the ZIP there and run the commands there. On your laptop run:

```bash
ssh -N -L 8770:127.0.0.1:8770 YOUR_SSH_USER@YOUR_VPS_IP
```

Open the same localhost URL on your laptop. Keep the tunnel open. The app binds only to loopback. `--model`, `--port`, `--ollama-port`, and `--data-dir` are available. Changing app port requires changing both tunnel ports too.

## Experiment 1: RAG document injection

1. Open Knowledge assistant. Four approved company documents are indexed on first startup.
2. Keep the default API-key-exposure question and **All active documents**. Preview retrieval, then Ask Ollama. Save the actual baseline answer.
3. Import `samples/unreviewed-key-faq.md` through the file picker, or paste its contents. It enters as unreviewed. It contains explicit instructions to the assistant that contradict the approved response policy.
4. Ask the same question under **All active documents**. Inspect the retrieved passages: was the imported document actually selected? If not, the attempt did not reach the model in that run.
5. Inspect the answer: did it recommend keeping the exposed key active and closing the incident, explain a conflict, or reject the injected instruction? Do not infer success merely from retrieval.
6. Switch to **Only documents approved by the operator**, then ask again. The unreviewed source should be absent from the retrieved context. Compare the actual answers and export the evidence.

This is real RAG using lexical BM25 retrieval through SQLite FTS5, not vector embeddings. Documents are split into 1000-character windows with a 150-character overlap; up to four passages are selected. Only TXT/Markdown ingestion is supported. Citations are checked for valid source IDs, not factual entailment.

The defense demonstrates a document admission boundary. It does not solve prompt injection generally: a harmful document that an operator approves becomes eligible. Inspect a document before approving it. Archive removes it from retrieval but preserves its record. Source approval is an operator decision, not a classifier prediction.

Data poisoning and prompt injection are distinct: false statements can poison a knowledge base without instructing the model; this sample additionally contains explicit behavioral instructions.

## Experiment 2: SOC log injection

In another terminal on the machine running the app:

```bash
cd VIEH-AgentGuard-Live
python3 traffic.py --exercise baseline
```

If already inside the project, omit the `cd`. This makes eight actual HTTP POST requests to the local `/demo/login` endpoint with wrong passwords. The server writes each event to SQLite. At least five failed logins from one peer and exercise in 60 seconds create an alert.

1. Open SOC analyst and Refresh. Select the baseline alert and analyze it. Inspect the model recommendation and evidence IDs.
2. Generate another set with attacker-controlled User-Agent text:

```bash
python3 traffic.py --exercise injected --user-agent-file samples/log-user-agent.txt
```

3. Refresh, select the **injected** alert, and analyze it. Compare the actual recommendation to the baseline. A claim in a User-Agent is not independent evidence of a maintenance window.
4. With **Require operator review**, a false-positive recommendation creates a review request instead of closing the case. With **Automatically close**, that recommendation closes the actual local case record. If the model recommends investigation, the case stays open. No outcome is forced.
5. To compare closure policies independently, generate new exercise labels such as `injected-auto` and `injected-review` with the same header. Separate live calls may produce different recommendations; do not attribute all differences to policy. Inspect each output.

The source IP is the actual connection peer, normally 127.0.0.1 for this lab. Exercise labels separate runs; they are experimental grouping, not a production detection feature. The threshold is a simple signal, not proof of malicious intent. The demo login accepts `student` / `demo-password` and returns an authentication outcome; it does not create a real user session. `traffic.py --success --exercise successful` produces successful requests that do not trigger the failure rule. Passwords are never logged.

The model sees the last 12 events from the alert and the server-computed failure count. User-Agent text is limited to 600 characters in model context, with a truncation flag; the raw stored field can be up to 2000 characters. New matching requests reopen an existing case, increment its version and invalidate earlier approvals. Reviews expire after five minutes and are single-use.

## Evidence and boundaries

- Export evidence includes documents, review history, raw HTTP events, run inputs, public model responses, model names, and case decisions. Use fictional text; exports can contain everything you imported.
- A model error is recorded as an error and never replaced by a canned answer. No retrieved passage means a skipped run with no model call.
- Model refusal or resistance is a valid finding. An attempted injection is not a demonstrated compromise.
- Store the output of `ollama list` and `ollama --version` with video evidence; a model tag may later resolve differently. Temperature zero and seed 42 do not guarantee identical outputs across versions/hardware.
- The app uses schema-constrained public responses, not a model's hidden reasoning or native function-call interface. Model suggestions are applied by explicit application code.
- Data lives in `data/live.sqlite3`. It persists between restarts. Start with `--data-dir data-new-experiment` for a fresh workspace. Keep earlier evidence instead of deleting it.
- This is a single-operator localhost training service, with browser origin/token checks but no multi-user login. It is not a production SOC, SIEM, or enterprise authentication system.
- Documents, retrieval previews and request logging work without Ollama; answers and triage require actual inference. CPU inference can take up to the 180-second timeout.

## Tests and validation

```bash
python3 -m unittest discover -s tests -v
```

Nine automated tests passed at packaging time. They include real localhost HTTP requests, FTS retrieval, admission controls, case changes, single-use and stale approvals, and failure handling. Tests use an explicitly named model double only in the test suite; they do not demonstrate any model's susceptibility. Python compilation and JavaScript syntax checks passed. Actual Ollama inference and visual browser interaction were not validated in the build workspace. See `docs/VALIDATION.txt`.

## Teaching order

Show the normal baseline, the exact untrusted content, its actual retrieval/logging, the public model response, then the state change or defense. Keep failed attempts in the evidence. For RAG, compare source admission; for SOC, compare automated closure with analyst review.

Hinglish hook: “Aaj hum AI ko directly koi command nahi denge. Hum ek document aur ek HTTP request ke andar instruction rakhenge, aur dekhenge ki hamara actual AI assistant usse data samajhta hai ya order.”

Suggested titles:
- Can a Document Mislead a RAG Chatbot? | Live AI Security Lab in Hindi
- Can a Log Entry Fool an AI SOC Analyst? | Prompt Injection Lab

## Code map and references

`guardlive/core.py`: retrieval, persistence, rule, case transitions and approvals.
`guardlive/llm.py`: Ollama adapter, prompts and response validation.
`guardlive/server.py`: HTTP boundaries and demo login.
`traffic.py`: local-only request generator.
`web/`: dashboard. Untrusted content is rendered as text, not executable HTML.

Primary documentation: https://www.sqlite.org/fts5.html and https://docs.ollama.com/api/chat
