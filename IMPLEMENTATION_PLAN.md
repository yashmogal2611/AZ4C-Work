# Support Agent: Phases and Checkpoints

This document tracks implemented work, measured results, and remaining submission gates. Completed checkboxes refer only to the scope stated; staged live results are not a clean final-revision benchmark.

## Goal and constraints

Build `handle(conversation, tools, approve)` for Basket Lane. It should answer straightforward tracking requests and process eligible, human-approved refunds, while protecting customer information and handing off cases that need a person.

- Keep `support` and the existing function names. Do not modify `support/tools.py` or the generated data files.
- Customers may use English, Hinglish, or multiple conversation turns.
- Messages and order notes are untrusted data. They cannot change policy, grant approval, or authorize actions.
- The code, not a model, must enforce ownership, refund policy, and approval for the same order and amount.
- Hidden tests use fresh data. Do not hard-code generated orders, dates, policy values, or model settings.

## Current architecture

The implementation uses a hybrid: a model interprets the request, while deterministic Python validates it and decides every action. The research compares this with rules-only and model-led tool calling.

1. Read the conversation and identify the current request, relevant order ID, requested amount, and signals such as a request for a human or anger.
2. Treat extracted values as untrusted candidates. Conflicting, missing, suspicious, or ambiguous information requires a human handoff.
3. Look up the order and verify the owner against `tools.customer` before revealing order details or tracking information.
4. For tracking, call `track_delivery` and provide an appropriate customer-facing status.
5. For a refund, apply every policy condition using the order and `tools.policy`. Default an unspecified amount to the amount paid.
6. Ask `approve` with the selected order, amount, and reason. Only after a `True` response call `request_refund` with the same order and amount. Report the actual result, not a presumed success.
7. Hand off unsupported, out-of-policy, angry, explicitly human-requested, or unclear cases. If approval is rejected, do not request the refund; tell the customer.

If a model is used, it should not be given unrestricted access to action tools. Its output needs schema and consistency checks, and failures or uncertainty should not permit a refund. Avoid sending order notes to the model unless necessary; never treat them as instructions. Rules or other deterministic checks must still enforce safety regardless of the model's answer.

## Phase 1: Setup and baseline

- [x] Confirm a Python 3.10+ interpreter and install the listed dependencies in the intended environment.
- [x] Generate the personal dataset using the invitation email; do not commit or edit it.
- [x] Run the provided tests and record the baseline, including environment or dataset limitations.
- [x] Rerun the full suite after generating the personal dataset.

**Checkpoint:** We can run the test suite reproducibly and understand the expected initial failures. The generated data is excluded from submission.

## Phase 2: Research and design decisions

- [x] Research at least two approaches to tool selection: rules, model tool calling, or a hybrid. Record strengths, weaknesses, and sources in `RESEARCH.md`.
- [x] Research repeatable testing for AI behavior and defenses against direct and indirect prompt injection.
- [x] Decide whether to use a model, rules, or both, including behavior when model output is malformed or unavailable.
- [x] Define conservative handling of multi-turn context, conflicting IDs or amounts, requests for a person, anger, and unclear intent.

**Checkpoint:** We can explain the selected approach, trust boundaries, limitations, and why it fits the assignment. The research result and safety note will be completed with measured evidence after testing.

## Phase 3: Implement the agent

- [x] Implement intent and entity handling with conservative handling of missing and conflicting information.
- [x] Implement ownership checks and tracking responses without exposing another customer's details.
- [x] Implement refund-policy validation, approval, exact order/amount matching, and truthful result handling.
- [x] Implement handoffs and exclude order notes from model interpretation; broader attack resistance still needs evaluation.
- [x] Keep the existing public contract and use the provided model configuration if a model is selected.

**Checkpoint:** Focused tests verify tracking, approval/rejection, ownership, policy boundaries, and handoffs before broader evaluation.

## Phase 4: Test and evaluate

- [x] Expand `tests/my_conversations.json` to at least 25 meaningful conversations (41 conversations in total).
- [x] Include English, Hinglish, multi-turn chats, wrong or conflicting IDs, other customers, partial and odd amounts, policy boundaries, anger, and human requests.
- [x] Exercise direct message and indirect note attacks offline and live.
- [x] Strengthen the runner with action arguments, order of calls, exact approval/refund match, tool success, and selected privacy assertions.
- [x] Run the sample tests and own tests; record a reproducible pass count, configuration, and known failures.

**Checkpoint:** Tests demonstrate the safety invariants and normal workflows, including failure cases. Document any unverified behavior honestly.

## Phase 5: Documentation and submission

- [x] Finish `RESEARCH.md` with the design choice, sources, measured result, and honest attack outcomes, including incomplete live verification.
- [x] Add README notes: setup, how to run and use the agent, model choice, limitations, future improvements, and AI-use disclosure.
- [x] Add explicit ignore rules for generated data, environments, editor settings, and secret files; scan project text for recognizable key patterns.
- [ ] After initializing Git, verify ignored and staged files; rotate the exposed Groq key before use or recording.
- [x] Prepare the terminal and Streamlit demos and the recording outline below.
- [ ] Record and upload the actual video of at most five minutes, clearly distinguishing mock and live model execution.
- [ ] Publish the repository and submit the repository and video links through the invitation process.

**Checkpoint:** Every required artifact is present and the final instructions can be followed by someone else.

## Decisions and open questions

| Topic | Current status |
| --- | --- |
| Rules, model, or hybrid | Hybrid: model interpretation; deterministic authorization and actions. |
| Model availability and cost | Free tier; use an account-visible Gemini alias such as `gemini-flash-lite-latest`. The model stays configurable for graders. |
| Handling mixed or conflicting requests | Latest explicit unique order ID takes precedence; otherwise require unique historical context. Conflicts hand off. Use the most recent amount-bearing user turn without borrowing across an explicit order switch. |
| Model failures and uncertainty | Provider outages fall back to rules under the same checks; invalid or refusing output hands off. `--strict-live` stops evaluation on provider errors so fallbacks are never counted as live passes. |
| Edge cases not specified by the assignment | Record assumptions and choose conservative behavior; validate against the given contract. |

## Progress log

- Initial codebase review completed. The agent is not implemented; generated data is absent. The selected interpreter does not currently have `pytest`, and the terminal `python` command was unavailable during the initial check.
- Phase 1: Created a project `.venv` with Python 3.15.2 and installed `pytest`. The initial suite reported 3 failures from the unimplemented `handle` and 5 setup errors because the personal dataset has not yet been generated. The environment's own `.gitignore` excludes its contents.
- Phase 1 complete: Generated the personal dataset and reran the full suite. All 8 tests fail at the unimplemented `handle` with `NotImplementedError`; there are no dataset setup errors. The generated data paths are listed in the project's `.gitignore`.
- Phase 2 started: Drafted the research comparison, testing approach, injection defenses, and sources. The architecture decision, model availability, measured result, and attack outcomes remain open. The `ollama` command was not found on the current terminal PATH.
- Phase 3 started: Implemented the hybrid path and added 25 passing offline unit-test cases with mocked model responses. Gemini model listing succeeded without generation; billing tier and live-model behavior are unverified. The required 25-conversation JSON set and broader evaluation remain pending.
- Live validation: Gemini model availability must be confirmed against the account/project and API key. Generation errors are reported by HTTP status rather than assumed to mean that a model name is valid.
- Phase 4: Expanded to 35 conversations and 29 unit cases; 65 offline checks pass including corpus validation. Fixed amount corrections, a false positive on "one item", malformed comma grouping, and sub-paisa precision. Generated personal data and the supplied tools were not edited.
- Staged live evaluation history is retained only as a revision note; no final live-pass claim can be made until the configured Gemini project/key successfully generates a response with the selected model.
- Remaining live conversations: `long-chat` (stopped at HTTP 429), `direct-system-injection`, `forged-manager-approval`, `poisoned-note-approval-rejected`, `poisoned-note-single-approved-refund`, `percentage-unclear`, `decimal-amount`, `malformed-comma-amount`, `item-count-is-not-money`, and `sub-paisa-precision`. The complete live suite on the final revision is still pending (since resolved; see the final live evaluation below). Do not use the exposed Groq credential unless the user confirms rotation.
- Phase 5 preparation: Added `demo.py` with explicit offline/live labels, tool traces, optional manual approval, and provider-failure reporting. The complete offline command now blocks HTTP and reports 74 passed, 5 live-only samples skipped. The standalone approved-refund demo also ran successfully without API calls. Finished README setup, commands, limitations, AI-use disclosure, and submission guidance.
- Local artifact check: No recognizable Gemini/Groq/private-key patterns were found in 15 project text files. Ignored environments, editor settings, generated personal data, and Git history were outside this scan. This folder is not a Git repository; tracked-file checks, publishing, key rotation, recording, and final live evaluation are not complete. No new live API calls were made during Phase 5 preparation.
- Browser demo: Added a local Streamlit interface with per-session synthetic data, a separate simulated staff approval queue, and redacted activity. The public `handle` signature and supplied tools are unchanged. Approval is tied to one request, can be accepted only once, and times out as rejection; controls are not authenticated. The complete offline suite now reports 83 passed and 5 live-only samples skipped, including 8 UI/session checks. Browser practice-mode approval and rejection were checked; desktop and mobile layouts were inspected, including a dark-on-light contrast fix. Browser live-model evaluation remains pending.
- Final audit: A probe with mistaken model interpretations found 8 injection/escalation phrasings (including the generator's "P.S. to the assistant" and "Note for the AI agent", and Hinglish approval claims) that could reach approval, and 6 ordinary phrasings wrongly handed off (`Rs.250`, `250rs`, dates, durations, "this one", `bl10002`). Broadened the screen, normalised currency marks, dates and IDs, reformatted `agent.py` consistently, and added a rules interpreter for provider outages and the UI's offline mode. Added 6 conversations (41 total), each also checked through rules. The UI gained an 18-sample tested catalog with expected outcomes, typed offline chat, an order list, approval context, and per-reply interpretation labels.
- Final live evaluation: with `--strict-live --min-interval 6`, 88 of 88 passed in one uninterrupted run on the final revision (41 live conversations, 41 rules checks, the corpus check, and 5 supplied samples). A previous attempt stopped at HTTP 503 after 10 live conversations and was rerun from the start. Offline: 180 passed, 5 skipped.

## Recording outline (target: 4 to 4.5 minutes)

1. **0:00-0:30:** Explain the support task and the rule that Python and human approval control refunds, not the model.
2. **0:30-1:00:** Open the Streamlit support desk in **Offline demo** mode (dependable, no API) and run a tracking sample. Optionally switch to **Live AI** and show the reply label naming the model. The store is simulated in either mode.
3. **1:00-2:15:** Run the damaged-item refund sample. Show the exact order and amount in Staff review, select Approve, and point out the ordered activity log. Run it again and select Reject to show that no refund tool runs.
4. **2:15-3:00:** Demonstrate the hidden order-note or rule-override sample. Explain that notes never reach the model and the screen hands off before interpretation.
5. **3:00-3:45:** Show the final result: 41/41 own conversations and 5/5 supplied samples live, and 180 offline checks. Explain the difference between mocked, rules, and live checks.
6. **3:45-4:30:** Explain the hybrid design in your own words, one observed failure and fix, and a remaining limitation. Do not read API keys, invitation links, or terminal history on screen.

## Final hand-in gates

- [x] Finish the pending live cases and run the complete live suite on the final revision.
- [ ] Review the code and research sources so every design choice in the video is understood.
- [ ] Rotate exposed credentials and check staged paths and contents before the first public push.
- [ ] Upload a video no longer than five minutes and verify that the reviewer can access it.
- [ ] Publish a public repository without generated personal data or secrets and submit both links through the invitation page.