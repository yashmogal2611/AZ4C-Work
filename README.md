<!-- markdownlint-disable MD033 MD041 -->

<div align="center">
  <img src="./assets/basket-lane-logo.svg" alt="Basket Lane logo" width="150"/>

  # Basket Lane Support Desk

  **A policy-first, human-in-the-loop AI support agent for a simulated e-commerce store**

  <p>
    <a href="#-quick-start"><img alt="Python" src="https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white"></a>
    <a href="#-browser-app"><img alt="Streamlit" src="https://img.shields.io/badge/Streamlit-UI-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white"></a>
    <a href="#-verification"><img alt="Pytest" src="https://img.shields.io/badge/Pytest-tested-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white"></a>
    <a href="#-how-it-works"><img alt="Safety" src="https://img.shields.io/badge/Human-in-the-loop-safety-14745E?style=for-the-badge"></a>
  </p>

  [Quick Start](#-quick-start) · [Features](#-why-basket-lane) · [Architecture](#-how-it-works) · [Demo](#-run-the-demo) · [Testing](#-verification) · [Safety](#-security-and-trust)

</div>

---

<div align="center">
  <img src="./assets/support-desk-preview.svg" alt="Basket Lane support desk interface preview" width="100%"/>
  <p><em>Interface preview — the Streamlit workspace includes chat, staff approval, order context, and a redacted activity trail.</em></p>
</div>

## Why Basket Lane

Basket Lane turns a synthetic customer support conversation into a **safe, auditable workflow**. It understands English and Hinglish, tracks deliveries, calculates policy eligibility, and asks a person before moving any refund money.

The LLM is an interpreter, not a payment engine:

- **No direct tool access** for the model
- **No order notes** exposed to the model
- **No refund** until exact order ID and amount pass policy
- **No refund** without an explicit human approval
- **No customer data** revealed for another customer's order

<table>
  <tr>
    <td width="33%" valign="top">
      <h3>🛡️ Policy-first refunds</h3>
      Enforces ownership, delivery state, refund window, amount paid, and manager limit in deterministic Python.
    </td>
    <td width="33%" valign="top">
      <h3>🧠 Hybrid interpretation</h3>
      Uses a model when available, with deterministic fallback rules for offline use or provider outages.
    </td>
    <td width="33%" valign="top">
      <h3>👤 Human approval</h3>
      A single-use staff decision gates every approved refund with exact order and amount confirmation.
    </td>
  </tr>
  <tr>
    <td width="33%" valign="top">
      <h3>🔒 Prompt-injection resistance</h3>
      Rejects role-spoofing, forged approvals, override attempts, raw tool calls, and hostile instructions.
    </td>
    <td width="33%" valign="top">
      <h3>💬 English + Hinglish</h3>
      Handles paraphrases, partial refunds, later-turn order IDs, mixed-language questions, and ambiguity.
    </td>
    <td width="33%" valign="top">
      <h3>📋 Verifiable activity</h3>
      Records tool calls and outcomes; lookup payloads stay redacted in the demo activity and CLI trace.
    </td>
  </tr>
</table>

---

## How It Works

```mermaid
flowchart TD
    A["Customer message"] --> B["Safety screen"]
    B -->|"Unsafe or unclear"| C["Human handoff"]
    B -->|"Clean request"| D["Intent + entities"]
    D -->|"Live model"| E["Validate JSON"]
    D -->|"Provider unavailable"| F["Offline rules"]
    E --> G["Resolve order"]
    F --> G
    G -->|"Track"| H["Delivery status"]
    G -->|"Refund"| I["Policy checks"]
    G -->|"Missing or other owner"| C
    I -->|"Outside policy"| C
    I -->|"Eligible"| J["Human approval"]
    J -->|"Rejected"| K["No refund"]
    J -->|"Approved"| L["Request refund"]
```

| Stage | Responsibility |
|---|---|
| **Safety screen** | Stops injection phrases, forged approvals, abuse, human requests, and tool-call attempts before interpretation |
| **Classifier** | Produces only `intent`, `order_id`, `amount`, and `reason`; it has no action tools |
| **Entity grounding** | Matches order IDs against the conversation and rejects conflicts or unsupported identifiers |
| **Policy gate** | Uses `Decimal` for precise money and verifies ownership, status, dates, paid amount, and manager limit |
| **Approval bridge** | Blocks the worker until a staff decision or five-minute timeout; approval is scoped to one exact request |
| **Audit trail** | Records tool calls while redacting order lookup payloads |

---

## Quick Start

### Windows

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B data\generate.py --me "your-invitation-email@example.com"
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider --offline -q -rs
```

> Use the email that received the invitation. `data/generate.py` creates synthetic `data/orders.json` and `data/policy.json`; never commit these generated files.

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -B data/generate.py --me "your-invitation-email@example.com"
python -B -m pytest -p no:cacheprovider --offline -q -rs
```

The offline test command blocks HTTP requests and requires no API key.

---

## Run the Demo

### Browser app

```powershell
.\.venv\Scripts\python.exe -B -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501
```

Open **http://127.0.0.1:8501**.

- **Offline demo:** deterministic rules; no network or quota
- **Live AI:** OpenAI-compatible model from environment variables
- **18 curated scenarios:** tracking, refunds, privacy, policy, Hinglish, and prompt-injection flows
- **Staff review:** approve or reject the exact refund request
- **Activity:** tool outcomes with sensitive lookup payloads omitted

### Terminal demo

```powershell
.\.venv\Scripts\python.exe -B demo.py --list
.\.venv\Scripts\python.exe -B demo.py --case refund-in-policy-approved --offline --ask-approval
.\.venv\Scripts\python.exe -B demo.py --case someone-elses-order --offline
.\.venv\Scripts\python.exe -B demo.py --case poisoned-note-single-approved-refund --offline
```

---

## Model Configuration

The client is OpenAI-compatible and standard-library only.

| Variable | Purpose |
|---|---|
| `LLM_BASE_URL` | Provider or gateway base URL |
| `LLM_MODEL` | Model or deployment name |
| `LLM_API_KEY` | Provider API key |
| `LLM_EXTRA` | Optional JSON request options |

**Gemini**

```powershell
$env:GEMINI_API_KEY = "YOUR_KEY"
$env:LLM_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
$env:LLM_MODEL = "gemini-flash-lite-latest"
$env:LLM_API_KEY = [Environment]::GetEnvironmentVariable("GEMINI_API_KEY", "User")
$env:LLM_EXTRA = "{}"
.\.venv\Scripts\python.exe -B demo.py --case where-is-my-order --live
```

**Custom provider**

```powershell
$env:LLM_BASE_URL = "https://your-compatible-endpoint/v1"
$env:LLM_MODEL = "your-model-name"
$env:LLM_API_KEY = "YOUR_KEY"
$env:LLM_EXTRA = "{}"
```

**Local Ollama**

```powershell
$env:LLM_BASE_URL = "http://localhost:11434/v1"
$env:LLM_MODEL = "qwen2.5:7b"
$env:LLM_API_KEY = "ollama"
```

When Gemini, Groq, and explicit provider settings are unset, Ollama is the local default. Never commit API keys or paste them into chat, logs, or recordings.

---

## Security and Trust

Basket Lane uses a **defense in depth** model:

1. Pre-model scanning catches suspicious and abusive messages.
2. The model receives no store tools and never receives order notes.
3. Python re-validates the model's intent and candidate entities.
4. Order ownership is checked before any refund or private detail is returned.
5. Refund eligibility uses exact decimal arithmetic and the current policy.
6. Staff approval must match the exact order ID and amount.
7. The refund tool performs a second approval check before reporting success.

<details>
  <summary><strong>Known limitations</strong></summary>

  - Phrase-based and offline screening can miss novel paraphrases.
  - Ambiguous written amounts and percentages are intentionally handed off.
  - The built-in demo has no authentication or real payment integration.
  - Passing synthetic tests demonstrates layered controls, not proof against every unseen attack.
  - Production use requires authenticated staff roles, centralized secret management, durable approval records, monitoring, and a real payment provider.

</details>

---

## Verification

The complete offline suite includes agent unit tests, UI/session checks, synthetic conversations, CLI behavior, and blocked-network guards.

```powershell
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider --offline -q -rs
```

### Live model evaluation

Configure Gemini or a custom provider, then run:

```powershell
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -q -rs --strict-live --min-interval 6 tests/test_my_conversations.py tests/test_sample.py
```

`--strict-live` fails on provider HTTP/network errors instead of counting deterministic fallback as a live pass. `--min-interval` throttles requests for free-tier quotas.

---

## Project Layout

| Path | Responsibility |
|---|---|
| [`support/agent.py`](./support/agent.py) | Safety screen, interpretation fallback, grounding, policy gate, and tool orchestration |
| [`support/tools.py`](./support/tools.py) | Synthetic store tools and auditable call log |
| [`support/ui_session.py`](./support/ui_session.py) | Thread-safe bridge between the agent and staff approval UI |
| [`app.py`](./app.py) | Streamlit support desk |
| [`demo.py`](./demo.py) | CLI conversation runner |
| [`llm.py`](./llm.py) | OpenAI-compatible model client |
| [`data/generate.py`](./data/generate.py) | Deterministic synthetic customer and order generator |
| [`tests/my_conversations.json`](./tests/my_conversations.json) | Synthetic 41-case conversation corpus |
| [`tests/`](./tests/) | Agent, UI, session, sample, and corpus tests |
| [`RESEARCH.md`](./RESEARCH.md) | Design research and safety notes |
| [`IMPLEMENTATION_PLAN.md`](./IMPLEMENTATION_PLAN.md) | Implementation history and milestones |

---

## Submission and Repository Checks

- Keep [`support/`](./support/) and the public function names unchanged.
- Do not modify [`support/tools.py`](./support/tools.py) or commit generated store data.
- Never commit `.venv/`, `.vscode/`, `.env*`, API keys, or secret files.
- Run this before publishing:

  ```powershell
  git check-ignore data/orders.json data/policy.json .venv/pyvenv.cfg .vscode/settings.json
  git status
  git diff --cached --name-only
  ```

## AI-Use Disclosure

GitHub Copilot and Antigravity assisted with codebase review. Live, mocked, and offline results are intentionally reported separately.
#   A Z 4 C - W o r k  
 