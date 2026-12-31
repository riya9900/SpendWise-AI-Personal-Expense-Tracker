"""Talk to an LLM provider over the OpenAI-style "chat completions" API.

Groq, Google Gemini and OpenAI all accept this format, so changing provider is
only a change of settings. Python's own urllib is enough: no SDK is needed.

The API key stays in this process. It is never logged or sent to the browser.
"""
import http.client
import json
import socket
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from urllib.parse import urlsplit

PROVIDERS = {
    "groq": "https://api.groq.com/openai/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "openai": "https://api.openai.com/v1",
}
LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")
MAX_REPLY_BYTES = 1_000_000


@dataclass
class Settings:
    provider: str = ""
    api_key: str = field(default="", repr=False)  # never printed
    model: str = ""
    base_url: str = ""
    consent: bool = False
    timeout: int = 30
    max_tokens: int = 1200
    problems: list = field(default_factory=list)  # why it cannot be used


class LLMError(Exception):
    """A message that is safe to show the user, and the HTTP status to send."""

    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status


def number(values, name, default, low, high):
    try:
        return min(high, max(low, int(values.get(name, default))))
    except ValueError:
        return default


def read_settings(values):
    s = Settings(
        provider=values.get("AI_PROVIDER", "").lower(),
        api_key=values.get("AI_API_KEY", ""),
        model=values.get("AI_MODEL", ""),
        consent=values.get("AI_DATA_CONSENT", "").lower() == "yes",
        timeout=number(values, "AI_TIMEOUT_SECONDS", 30, 1, 120),
        max_tokens=number(values, "AI_MAX_TOKENS", 1200, 100, 4000),
    )
    if s.provider == "custom":
        s.base_url = values.get("AI_BASE_URL", "").rstrip("/")
        parts = urlsplit(s.base_url)
        # Never send the key or your figures over an unencrypted network.
        if not (parts.scheme == "https" or
                (parts.scheme == "http" and parts.hostname in LOCAL_HOSTS)):
            s.problems.append("AI_BASE_URL must start with https://")
    elif s.provider in PROVIDERS:
        s.base_url = PROVIDERS[s.provider]
    else:
        s.problems.append("AI_PROVIDER must be groq, gemini, openai or custom")
    for name, value in (("AI_API_KEY", s.api_key), ("AI_MODEL", s.model)):
        if not value:
            s.problems.append(f"{name} is not set")
    if s.api_key and not (s.api_key.isascii() and s.api_key.isprintable()):
        s.problems.append("AI_API_KEY contains characters a key cannot have")
    return s


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Following a redirect could send the API key to another server."""

    def redirect_request(self, *args, **kwargs):
        return None


def chat(settings, messages, tools, tool_choice="auto"):
    """Send one request and return the model's message (a dictionary)."""
    body = {"model": settings.model, "messages": messages, "tools": tools,
            "tool_choice": tool_choice, "max_completion_tokens": settings.max_tokens}
    request = urllib.request.Request(
        f"{settings.base_url}/chat/completions", data=json.dumps(body).encode("utf-8"),
        headers={"Authorization": f"Bearer {settings.api_key}",
                 "Content-Type": "application/json", "User-Agent": "SpendWiseAI/1.0"},
        method="POST")
    handlers = [NoRedirect]
    if urlsplit(settings.base_url).hostname in LOCAL_HOSTS:
        handlers.append(urllib.request.ProxyHandler({}))
    opener = urllib.request.build_opener(*handlers)
    slow = LLMError("The AI provider took too long to answer. Please try again.", 504)
    try:
        with opener.open(request, timeout=settings.timeout) as response:
            data = json.loads(response.read(MAX_REPLY_BYTES))
        choice = data["choices"][0]
        message = choice["message"]
        if not isinstance(message, dict):
            raise ValueError
    except urllib.error.HTTPError as error:
        raise http_problem(error.code) from None
    except (TimeoutError, socket.timeout):
        raise slow from None
    except urllib.error.URLError as error:
        if isinstance(error.reason, (TimeoutError, socket.timeout)):
            raise slow from None
        raise LLMError("Could not reach the AI provider. Check your internet "
                       "connection.") from None
    except (OSError, http.client.HTTPException):
        raise LLMError("The connection to the AI provider failed.") from None
    except (ValueError, KeyError, IndexError, TypeError):
        raise LLMError("The AI provider sent a reply the app could not read.") from None
    if choice.get("finish_reason") == "length" and not message.get("tool_calls"):
        raise LLMError("The answer was cut off. Ask a narrower question, or raise "
                       "AI_MAX_TOKENS.")
    return message


def http_problem(code):
    if code in (401, 403):
        return LLMError("The AI provider refused the request. Check AI_API_KEY.")
    if code == 404:
        return LLMError("The provider could not find that model. Check AI_MODEL.")
    if code == 429:
        return LLMError("The provider's usage limit is reached. Wait a minute and try "
                        "again.", 429)
    if code in (400, 413, 422):
        return LLMError("The AI provider rejected the request. Check that AI_MODEL "
                        "supports tool calling, or clear the conversation.")
    return LLMError(f"The AI provider had a problem (status {code}). Try again later.")
