"""The chat API. The browser never sees the API key."""
import threading
import time
from collections import deque

from flask import Blueprint, current_app, jsonify

from ..services import assistant, llm
from ..services.validation import ValidationError
from .transactions import handle_validation_error, read_json

bp = Blueprint("assistant", __name__, url_prefix="/api/assistant")
bp.register_error_handler(ValidationError, handle_validation_error)

MAX_MESSAGES = 9          # the new question and four earlier exchanges
MAX_QUESTION_CHARS = 500
LIMITS = ((60, 8), (24 * 60 * 60, 100))  # (seconds, questions allowed)

SETUP = ("The assistant is not set up yet. Add your settings to a .spendwise.env "
         "file in your user folder and restart the app (see README.md).")
NO_CONSENT = ("Set AI_DATA_CONSENT=yes to allow relevant financial data to be sent "
              "to your AI provider, then restart the app.")

lock = threading.Lock()


def settings():
    return llm.read_settings(current_app.config["AI_SETTINGS"])


def too_many_requests():
    """A simple limit kept in memory. It resets when the app restarts."""
    now = time.monotonic()
    with lock:
        history = current_app.extensions.setdefault("assistant_requests", deque())
        while history and now - history[0] > LIMITS[-1][0]:
            history.popleft()
        for seconds, allowed in LIMITS:
            if sum(now - moment < seconds for moment in history) >= allowed:
                return True
        history.append(now)
    return False


def read_history(data):
    error = ValidationError({"messages": f"Send 1 to {MAX_MESSAGES} messages that "
                             "alternate user and assistant, ending with your question "
                             f"(at most {MAX_QUESTION_CHARS} characters)."})
    messages = data.get("messages")
    if not isinstance(messages, list) or not 1 <= len(messages) <= MAX_MESSAGES \
            or len(messages) % 2 == 0:
        raise error
    history = []
    for position, item in enumerate(messages):
        role = "user" if position % 2 == 0 else "assistant"
        limit = MAX_QUESTION_CHARS if role == "user" else assistant.MAX_REPLY_CHARS
        # "system" and "tool" messages can only be created by the server.
        if not isinstance(item, dict) or item.get("role") != role \
                or not isinstance(item.get("content"), str) \
                or not 0 < len(item["content"].strip()) <= limit:
            raise error
        history.append({"role": role, "content": item["content"].strip()})
    return history


@bp.get("/status")
def status():
    if current_app.config["DEMO"]:
        return jsonify(ready=False, message="The assistant is turned off in this public demo.",
                       problems=[], provider=None, model=None)
    current = settings()
    ready = not current.problems and current.consent
    message = None if ready else (SETUP if current.problems else NO_CONSENT)
    return jsonify(ready=ready, message=message, problems=current.problems,
                   provider=current.provider if ready else None,
                   model=current.model if ready else None)


@bp.post("/chat")
def chat():
    data = read_json()
    if not isinstance(data, dict):
        raise ValidationError({"body": "Send a JSON object."})
    current = settings()
    if current.problems:
        return jsonify(error=SETUP, problems=current.problems), 503
    if not current.consent:
        return jsonify(error=NO_CONSENT), 403
    if data.get("consent") is not True:
        return jsonify(error="Tick the box to agree before asking a question."), 403
    history = read_history(data)
    if too_many_requests():
        return jsonify(error="Too many questions. Wait a minute and try again."), 429
    try:
        return jsonify(assistant.answer(current, history))
    except llm.LLMError as error:
        # Only the fixed message is logged: never the question, data or key.
        current_app.logger.warning("Assistant: %s", error)
        return jsonify(error=str(error)), error.status
