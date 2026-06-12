"""
retraining_monitor.py — Background polling thread that auto-triggers LoRA
fine-tuning when the labelled sample count crosses MIN_SAMPLES.

Runs as a daemon thread so it dies cleanly when Streamlit exits.
Uses st.session_state flags so the UI can display live status.
"""

import logging
import threading
import time
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)

CHECK_INTERVAL_SECONDS = int(60)   # How often to poll the DB (1 min default)

# Shared state dict — written by the monitor thread, read by the UI
_state: dict = {
    "status":        "idle",          # idle | checking | training | done | error
    "last_checked":  None,            # datetime
    "last_trained":  None,            # datetime
    "last_result":   None,            # TrainingResult | None
    "samples_seen":  0,
}
_lock    = threading.Lock()
_thread: Optional[threading.Thread] = None


def get_status() -> dict:
    """Thread-safe snapshot of monitor state for the UI."""
    with _lock:
        return dict(_state)


def _update(**kwargs) -> None:
    with _lock:
        _state.update(kwargs)


def _monitor_loop() -> None:
    """Runs in a daemon thread.  Polls DB and fires training when ready."""
    from src.training import MIN_SAMPLES, count_labelled_samples, run_lora_finetuning

    logger.info("Retraining monitor started (interval=%ds, threshold=%d).",
                CHECK_INTERVAL_SECONDS, MIN_SAMPLES)

    while True:
        try:
            _update(status="checking", last_checked=datetime.now())
            counts = count_labelled_samples()
            total  = counts["total"]
            _update(samples_seen=total)

            if total >= MIN_SAMPLES:
                logger.info("Threshold reached (%d samples). Launching fine-tuning…", total)
                _update(status="training")
                result = run_lora_finetuning(force=False)
                _update(
                    status="done" if result.success else "error",
                    last_trained=datetime.now(),
                    last_result=result,
                )
            else:
                _update(status="idle")

        except Exception as exc:
            logger.exception("Monitor loop error: %s", exc)
            _update(status="error")

        time.sleep(CHECK_INTERVAL_SECONDS)


def start_monitor() -> None:
    """
    Launch the background monitor thread exactly once per process.
    Safe to call multiple times (Streamlit reruns it on every interaction).
    """
    global _thread
    if _thread is not None and _thread.is_alive():
        return

    _thread = threading.Thread(target=_monitor_loop, daemon=True, name="retraining-monitor")
    _thread.start()
    logger.info("Retraining monitor thread started.")
