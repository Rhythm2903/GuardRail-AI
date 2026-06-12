"""
app.py — GuardRail AI · Streamlit front-end.

Tabs:
  1. Community Feed   — simulate user posting with real-time moderation
  2. Moderator Queue  — human-in-the-loop review / labelling
  3. Analytics        — aggregate metrics for the current dataset
"""

import streamlit as st

from src.database import (
    init_db,
    log_interaction,
    get_moderator_queue,
    update_moderator_status,
    get_analytics,
)
from src.inference import ModerationEngine
from src.reflection import generate_reflection
from src.retraining_monitor import get_status as get_retraining_status, start_monitor
from src.training import MIN_SAMPLES, count_labelled_samples, run_lora_finetuning
from src.utils import highlight_toxic_tokens, scrub_pii, get_or_create_session_id

# ---------------------------------------------------------------------------
# Bootstrap
# ---------------------------------------------------------------------------

init_db()
start_monitor()


@st.cache_resource(show_spinner="Loading multilingual model…")
def load_engine() -> ModerationEngine:
    return ModerationEngine()


engine = load_engine()

# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="GuardRail AI",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
  [data-testid="stAppViewContainer"] { background: #f5f7f9; }
  button[kind="primary"] { border-radius: 8px !important; }
  .stMetric { background: white; padding: 1rem; border-radius: 8px; }

  /* Reflection card styles */
  .reflection-mild     { border-left: 4px solid #f59e0b; background: #fffbeb; }
  .reflection-moderate { border-left: 4px solid #f97316; background: #fff7ed; }
  .reflection-severe   { border-left: 4px solid #ef4444; background: #fef2f2; }
  .reflection-card {
    padding: 14px 18px;
    border-radius: 8px;
    margin: 12px 0;
    line-height: 1.6;
    font-size: 0.95rem;
  }
</style>
""", unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------

st.sidebar.title("🛡️ GuardRail AI")
st.sidebar.caption("Real-time multilingual content moderation")

tab_choice = st.sidebar.radio(
    "Navigation",
    ["Community Feed", "Moderator Queue", "Analytics"],
    label_visibility="collapsed",
)

st.sidebar.markdown("---")
st.sidebar.success("🤖 XLM-RoBERTa: Ready")
st.sidebar.info("🗄️ Storage: SQLite (local)")
st.sidebar.caption("ℹ️ PII is scrubbed before storage.")

# ---------------------------------------------------------------------------
# Session state
# ---------------------------------------------------------------------------

session_id = get_or_create_session_id()

if "chat_feed" not in st.session_state:
    st.session_state.chat_feed = []
if "local_context" not in st.session_state:
    st.session_state.local_context = []

# ---------------------------------------------------------------------------
# Severity UI helpers
# ---------------------------------------------------------------------------

_SEVERITY_ICON = {
    "mild":     "🟡",
    "moderate": "🟠",
    "severe":   "🔴",
}

_SEVERITY_LABEL = {
    "mild":     "Mild concern",
    "moderate": "Moderate concern",
    "severe":   "Serious concern",
}


# ---------------------------------------------------------------------------
# Pre-post behavioural nudge dialog — now with AI reflection
# ---------------------------------------------------------------------------

@st.dialog("⚠️ Pause Before You Post")
def launch_nudge(text: str, reason: str, score: float) -> None:
    # Generate AI reflection (shown while user reads the warning)
    with st.spinner("Generating personalised reflection…"):
        reflection = generate_reflection(
            text=text,
            score=score,
            reason=reason,
        )

    severity      = reflection.severity
    severity_icon = _SEVERITY_ICON.get(severity, "🟡")
    severity_label = _SEVERITY_LABEL.get(severity, "Concern")

    # Header
    st.markdown(f"### {severity_icon} {severity_label} · {score:.0%} confidence")

    # Highlighted content
    highlighted = highlight_toxic_tokens(text)
    st.markdown(
        f"<div style='padding:10px;border-left:4px solid #ff4b4b;"
        f"background:#fff5f5;border-radius:4px;margin-bottom:12px'>{highlighted}</div>",
        unsafe_allow_html=True,
    )

    st.caption(f"**Model insight:** {reason}")

    # Divider
    st.markdown("---")

    # AI Reflection card
    lang_badge = f"🌐 {reflection.detected_language}" if not reflection.fallback else ""
    st.markdown(
        f"**A moment to reflect** {lang_badge}",
    )

    css_class = f"reflection-card reflection-{severity}"
    reflection_html = reflection.message.replace("\n", "<br>")
    st.markdown(
        f"<div class='{css_class}'>{reflection_html}</div>",
        unsafe_allow_html=True,
    )

    if reflection.fallback:
        st.caption("⚠️ AI reflection unavailable — showing default message.")

    st.markdown("---")

    col_cancel, col_post = st.columns(2)
    with col_cancel:
        if st.button("✏️ Edit My Message", use_container_width=True):
            st.rerun()
    with col_post:
        if st.button("Post Anyway", type="primary", use_container_width=True):
            clean_text = scrub_pii(text)
            log_interaction(
                session_id=session_id,
                user_text=clean_text,
                context_window=st.session_state.local_context[-5:],
                toxicity_score=score,
                xai_reason=reason,
                ai_action="Flagged_But_Overridden",
                moderator_status="Overridden_by_User",
            )
            st.session_state.chat_feed.append({"text": text, "status": "⚠️ Bypassed"})
            st.session_state.local_context.append(text)
            st.toast("Posted — flagged for moderator review.", icon="📝")
            st.rerun()


# ---------------------------------------------------------------------------
# Tab 1 — Community Feed
# ---------------------------------------------------------------------------

if tab_choice == "Community Feed":
    st.title("🗣️ Community Feed")
    st.caption(
        "Type a message to test real-time moderation. "
        "Supports English"
    )

    # Feed history
    st.markdown("### Live Feed")
    if not st.session_state.chat_feed:
        st.info("No messages yet. Type one below to get started.")
    else:
        for item in st.session_state.chat_feed:
            with st.chat_message("user"):
                st.write(f"{item['text']}    *{item['status']}*")

    st.markdown("---")

    user_input = st.text_area(
        "Compose message",
        placeholder="Type a message…",
        height=100,
        key="user_msg_input",
        label_visibility="collapsed",
    )

    char_count = len(user_input)
    if char_count > 400:
        st.caption(f"⚠️ {char_count}/512 characters (hard limit is 512)")

    if st.button("Submit", type="primary", disabled=not user_input.strip()):
        raw_text    = user_input.strip()
        context_snap = st.session_state.local_context[-5:]

        result = engine.predict(raw_text, context_window=context_snap)

        if result.is_toxic:
            launch_nudge(raw_text, result.reason, result.score)
        else:
            clean_text = scrub_pii(raw_text)
            log_interaction(
                session_id=session_id,
                user_text=clean_text,
                context_window=context_snap,
                toxicity_score=result.score,
                xai_reason=result.reason,
                ai_action="Allowed",
                moderator_status="Pending",
            )
            st.session_state.chat_feed.append({"text": raw_text, "status": "✅ Allowed"})
            st.session_state.local_context.append(raw_text)
            st.success("Message posted.")
            st.rerun()


# ---------------------------------------------------------------------------
# Tab 2 — Moderator Queue
# ---------------------------------------------------------------------------

elif tab_choice == "Moderator Queue":
    st.title("📥 Moderator Queue")
    st.caption(
        "Review flagged submissions and user overrides. "
        "Your decisions feed directly into the retraining dataset."
    )

    queue = get_moderator_queue()

    if not queue:
        st.success("✅ Queue is clear — nothing awaiting review.")
    else:
        st.write(f"**{len(queue)} item(s)** need review:")

        for record in queue:
            with st.container(border=True):
                col_text, col_meta = st.columns([3, 1])

                with col_text:
                    st.markdown(f"**Message:** `{record['user_text']}`")
                    try:
                        import json
                        ctx = json.loads(record["context_window"] or "[]")
                        if ctx:
                            st.caption(f"**Context:** {' → '.join(ctx[-3:])}")
                    except Exception:
                        pass
                    st.caption(f"**AI Reason:** {record['xai_reason']}")
                    st.caption(f"🕐 {record['timestamp']}")

                with col_meta:
                    st.metric("Risk Score", f"{record['toxicity_score']:.0%}")
                    status_colour = (
                        "🔴" if record["moderator_status"] == "Overridden_by_User" else "🟡"
                    )
                    st.markdown(f"**Status:** {status_colour} `{record['moderator_status']}`")

                btn1, btn2, _ = st.columns([1, 1, 2])
                with btn1:
                    if st.button(
                        "✅ Confirm Toxic", key=f"confirm_{record['id']}", use_container_width=True
                    ):
                        update_moderator_status(record["id"], "Confirmed_Hate")
                        st.success("Added to retraining set.")
                        st.rerun()
                with btn2:
                    if st.button(
                        "❌ False Positive", key=f"false_{record['id']}", use_container_width=True
                    ):
                        update_moderator_status(record["id"], "False_Positive")
                        st.toast("Marked as false positive.")
                        st.rerun()


# ---------------------------------------------------------------------------
# Tab 3 — Analytics + Retraining
# ---------------------------------------------------------------------------

elif tab_choice == "Analytics":
    import pandas as pd

    st.title("📊 Analytics")
    st.caption("Aggregate view of all moderation activity in this database.")

    stats = get_analytics()

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Total Messages",   stats["total"])
    k2.metric("Flagged",          stats["flagged"])
    k3.metric("Bypassed by User", stats["overridden"])
    k4.metric("Avg Risk Score",   f"{stats['avg_score']:.0%}")

    st.markdown("---")

    col_left, col_right = st.columns(2)

    with col_left:
        st.subheader("Moderator Decisions")
        decisions = {
            "Confirmed Hate": stats["confirmed"],
            "False Positive": stats["false_positives"],
            "Bypassed":       stats["overridden"],
            "Allowed":        stats["allowed"],
        }
        df_decisions = pd.DataFrame(decisions.items(), columns=["Category", "Count"])
        st.bar_chart(df_decisions.set_index("Category"))

    with col_right:
        st.subheader("7-Day Volume Trend")
        if stats["trend"]:
            df_trend = pd.DataFrame(stats["trend"]).rename(
                columns={"day": "Date", "n": "Messages"}
            )
            st.line_chart(df_trend.set_index("Date"))
        else:
            st.info("Not enough data yet for a trend chart.")

    st.markdown("---")
    st.subheader("🔁 Adaptive Retraining")

    counts        = count_labelled_samples()
    monitor_state = get_retraining_status()
    labelled      = counts["total"]
    progress_pct  = min(labelled / MIN_SAMPLES, 1.0)

    col_prog, col_counts = st.columns([2, 1])
    with col_prog:
        st.caption(f"Labelled samples toward auto-retrain threshold ({MIN_SAMPLES})")
        st.progress(progress_pct, text=f"{labelled} / {MIN_SAMPLES} samples")
    with col_counts:
        st.metric("Confirmed Hate",  counts["confirmed_hate"])
        st.metric("False Positives", counts["false_positive"])

    status_map = {
        "idle":     ("⏳ Waiting for more labels", "info"),
        "checking": ("🔍 Checking sample count…",  "info"),
        "training": ("⚙️ Fine-tuning in progress…","warning"),
        "done":     ("✅ Last run succeeded",       "success"),
        "error":    ("❌ Last run failed",           "error"),
    }
    status_label, status_type = status_map.get(
        monitor_state["status"], ("Unknown", "info")
    )
    getattr(st, status_type)(
        f"**Auto-monitor:** {status_label}"
        + (f"  |  Last checked: {monitor_state['last_checked'].strftime('%H:%M:%S') if monitor_state['last_checked'] else 'never'}")
    )

    if monitor_state["last_result"]:
        r = monitor_state["last_result"]
        if r.success:
            st.success(
                f"Last run used **{r.samples_used} samples** — "
                f"eval accuracy **{r.eval_accuracy:.2%}**. "
                f"Adapter saved to `{r.adapter_path}`"
            )
        else:
            st.warning(f"Last run message: {r.message}")

    st.markdown("**Manual trigger** — run fine-tuning now regardless of sample count:")
    col_btn, col_note = st.columns([1, 3])
    with col_btn:
        trigger = st.button(
            "🚀 Run Fine-Tuning Now",
            type="primary",
            disabled=(monitor_state["status"] == "training"),
            use_container_width=True,
        )
    with col_note:
        st.caption(
            "Requires: `pip install peft mlflow datasets accelerate scikit-learn`  \n"
            "Training runs in the background — monitor status updates every minute."
        )

    if trigger:
        if labelled == 0:
            st.error("No labelled samples yet. Label some items in the Moderator Queue first.")
        else:
            import threading
            from src.training import run_lora_finetuning

            def _run():
                from src.retraining_monitor import _update
                _update(status="training")
                result = run_lora_finetuning(force=True)
                from datetime import datetime
                _update(
                    status="done" if result.success else "error",
                    last_trained=datetime.now(),
                    last_result=result,
                )

            threading.Thread(target=_run, daemon=True, name="manual-retrain").start()
            st.info("Fine-tuning started in the background. Refresh this tab to see updates.")