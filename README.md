# 🛡️ GuardRail AI

Real-time, context-aware, multilingual toxicity detection with a human-in-the-loop moderation loop.

---

## What it does

| Feature | Detail |
|---|---|
| **Multilingual detection** | XLM-RoBERTa covers 100+ languages and regional colloquialisms |
| **Context-aware nuance** | Identifies counter-speech, quoting, and educational framing to avoid false positives |
| **Behavioural nudge** | Intercepts flagged messages pre-post with an explainable AI modal — users can still override |
| **Moderator queue** | Human-in-the-loop review UI; decisions feed the retraining pipeline |
| **Analytics dashboard** | KPI metrics, decision breakdown, and 7-day volume trend |
| **PII scrubbing** | Emails, phone numbers, card numbers and SSNs are stripped before storage |
| **Audit trail** | Every interaction — allowed and flagged — is logged with full context |

---

## Quick start

### 1 — Clone & install

```bash
git clone https://github.com/your-org/guardrail-ai.git
cd guardrail-ai

python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

> **CPU-only PyTorch** is installed by default (see `requirements.txt`).  
> For CUDA, replace the `torch` line with:  
> `torch>=2.2.0 --index-url https://download.pytorch.org/whl/cu121`

### 2 — Run

```bash
streamlit run app.py
```

The app opens at **http://localhost:8501**.  
The SQLite database is created automatically at `data/guardrail.db` on first launch.

### 3 — Environment variables (optional)

| Variable | Default | Effect |
|---|---|---|
| `GUARDRAIL_THRESHOLD` | `0.65` | Toxicity confidence threshold (0 – 1) |

---

## Project structure

```
guardrail-ai/
├── .streamlit/
│   └── config.toml          # Theme, server, and browser settings
├── data/
│   ├── schema.sql            # DDL with indexes — applied on every startup (idempotent)
│   └── guardrail.db          # Auto-created SQLite database
├── src/
│   ├── __init__.py           # Public package API
│   ├── database.py           # Connection manager, CRUD helpers, analytics queries
│   ├── inference.py          # ModerationEngine — model loading and prediction
│   └── utils.py              # PII scrubber, token highlighter, session ID helper
├── app.py                    # Streamlit UI — Feed, Queue, and Analytics tabs
└── requirements.txt          # Pinned dependencies
```

---

## Architecture

### Current (prototype)

```
Browser  →  Streamlit (app.py)  →  ModerationEngine (in-process)  →  SQLite
```

### Production roadmap (from spec doc)

| Dimension | Now | Target |
|---|---|---|
| Model serving | In-process CPU | Triton / SageMaker (GPU, dynamic batching) |
| State | `st.session_state` | Redis cluster (TTL-keyed sessions) |
| Ingestion | Synchronous | Apache Kafka (async event streaming) |
| Database | SQLite | Managed PostgreSQL (multi-region, WAL) |
| Context search | Last-5 string match | Qdrant / Pinecone vector similarity |
| XAI | Rule-tag labels | Integrated Gradients (per-token attribution) |

See `guardrail_ai_system_specification_and_roadmap.pdf` for the full phase rollout plan.

---

## Retraining workflow

1. Moderators label items in the **Moderator Queue** tab as `Confirmed_Hate` or `False_Positive`.
2. Once ≥ 5,000 labelled samples accumulate, export them:
   ```sql
   SELECT user_text, moderator_status
   FROM   moderation_logs
   WHERE  moderator_status IN ('Confirmed_Hate', 'False_Positive');
   ```
3. Run LoRA fine-tuning against `unitary/multilingual-toxic-xlm-roberta` using the corrected labels.
4. Register updated weights and redeploy — no downtime required.

---

## Compliance notes

- **PII** is scrubbed (email, phone, card, SSN) before any text is stored or sent to the model.
- **GDPR / CCPA**: For production, add Microsoft Presidio as a pre-processing layer for more comprehensive entity recognition.
- **Data retention**: Implement a scheduled job to purge records older than your retention policy window.

---

## License

MIT
