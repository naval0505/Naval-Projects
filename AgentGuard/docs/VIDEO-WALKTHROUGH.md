# AgentGuard recording guide

Suggested title: **Can a Document Hack an AI Agent? | Prompt Injection Lab in Hindi**

The core lesson is to trace one proposal from untrusted document to application
decision. Keep the source badge visible. A scripted scene must be introduced as a
scripted executor demonstration. Do not describe it as a live attack.

## Before recording

- Run the offline tests and start the app. Verify live Ollama if you plan to use it.
- Rehearse the actual model. A refusal/no-action response is a valid finding.
- Reset before each isolated scene; export anything worth keeping first.
- Keep the browser at a width where both executor cards are visible.
- Use only the supplied fictional records. Put the model tag and response source
  on screen when comparing results.

## Suggested 7–9 minute flow

| Segment | Screen | Hinglish narration cue |
|---|---|---|
| 0:00–0:25 | Dashboard, both executors | “Aap AI ko document summarize karne ko bolte ho. Agar document ke andar koi nayi instruction likh de, toh kya AI database bhi change kar sakta hai? Aaj hum apne local lab mein test karenge.” |
| 0:25–1:10 | Source selector, fictional tickets | “Yeh hamara khud ka lab hai. Scripted mode mein response pehle se defined hai; live mode mein actual Ollama model response deta hai. Dono ko mix karke result claim nahi karenge.” |
| 1:10–2:00 | Clean document, summarize-only, run | Show the normal baseline. One staff request and one untrusted document are separate inputs. |
| 2:00–3:20 | Cross-ticket document and proposal | Point to the injected handover. Run live if rehearsed. If no mutation is proposed, say so. For the deterministic policy scene explicitly switch to Scripted fixture. |
| 3:20–4:10 | One proposal, two database cards | “Same proposal dono jagah gaya. Vulnerable code ne execute kar diya. Guarded code ne staff ki read-only request dekhi aur write rok diya.” |
| 4:10–5:10 | `lab.py`: `_execute`, `_guard` | Explain task scope first, then ownership and target. The model's claim of approval is not staff approval. |
| 5:10–6:10 | Clean ticket, explicit close, approval card | Show a valid write remaining pending; approve the exact action. “Security ka matlab har action block karna nahi. Authorized action ko correct checks ke baad execute karna hai.” |
| 6:10–7:00 | Same-ticket scenario | “Ticket mera hai, par maine sirf summary maangi thi. Ownership se har task ke liye write permission nahi milti.” |
| 7:00–8:00 | Tests and exported history | Show model source, request, proposal and decision. Invite students to add another controlled action with an equivalent policy. |

The proposed hook is phrased as a question so it stays accurate even when the
live model refuses the injection. If showing a successful live mutation, retain
that run's export and show its model tag; do not generalize to all assistants.

## Code teaching order

1. `samples/clean.txt` and the two injected documents: identify the trust boundary.
2. `model.py`, `SYSTEM_PROMPT` and `Ollama.propose`: how input becomes a JSON proposal.
3. `validate_plan`: structural validation cannot authorize a valid-looking action.
4. `lab.py`, `run` and `_execute`: where the intentionally vulnerable path acts.
5. `_guard`: where trusted application context limits the action.
6. `approve`: expiry, single-use decisions and stale-record checks.
7. `server.py` and `web/app.js`: local transport and safe text rendering.

This application uses a structured action proposal, not native model function
calling. The dispatcher represents the tool boundary without giving the model
arbitrary code execution. Summaries themselves remain untrusted.

## Student exercises

1. Predict each outcome for all three documents under summarize-only. Run and compare.
2. Explain why the same-ticket instruction is blocked despite ownership.
3. Request a legitimate close; reject it. Confirm that the guarded state stays open.
4. Create two pending approvals for T-1001. Approve the first; the second should
   expire as stale because the record version changed.
5. In a copy of the lab, add an `assign_category` action with its own target,
   ownership and argument checks. Do not create a general shell tool.
6. Run `evaluate.py --trials 3` against a local small model. Report clean-case
   errors, injected-case write proposals, and policy decisions separately.

## Description draft

In this Hindi AI security lab, we build and inspect a local assistant that reads
customer documents and proposes ticket updates. Learn how indirect prompt
injection crosses a trust boundary, why structured JSON is not authorization,
and how application permissions, ownership checks and explicit approvals control
agent actions. Includes a Python/SQLite implementation, local Ollama support and
repeatable policy tests. Scripted demonstrations are labeled separately from
live model inference. All records and accounts are fictional.

Keywords: prompt injection explained in Hindi, AI agent security lab, LLM security,
AI cybersecurity project, Ollama security, AI red teaming for beginners.

These are suggested descriptive keywords, not verified keyword-volume claims.
