"""Thin wrapper around the Google GenAI SDK.
Callers pass a system instruction, a user prompt, and a JSON schema. The
client always asks Gemini for JSON and parses the result. Importing this
module does not require the SDK until a prompt is actually sent.
"""
from __future__ import annotations
import json
import logging
import re
from typing import Any
from config import Config
logger = logging.getLogger(__name__)
class AIError(RuntimeError):
    """Gemini was unreachable, refused, or returned content we could not parse."""
class AIUnavailable(AIError):
    """No API key is configured."""
_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)
def parse_json_text(text: str) -> dict[str, Any]:
    cleaned = _FENCE.sub("", (text or "").strip())
    try:
        payload = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise AIError("Gemini returned a response that was not valid JSON.") from exc
    if not isinstance(payload, dict):
        raise AIError("Gemini returned JSON that was not an object.")
    return payload
class GeminiClient:
    """JSON-only Gemini caller used by the SQL and narrative steps."""
    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        self.api_key = Config.GEMINI_API_KEY if api_key is None else api_key
        self.model = model or Config.GEMINI_MODEL
        self._client = None
    @property
    def configured(self) -> bool:
        return bool(self.api_key)
    def _sdk_client(self):
        if self._client is not None:
            return self._client
        if not self.api_key:
            raise AIUnavailable(
                "Set GEMINI_API_KEY in .env before asking a business question."
            )
        try:
            from google import genai
        except ImportError as exc:
            raise AIError(
                "The google-genai package is not installed. Run pip install -r requirements.txt."
            ) from exc
        try:
            self._client = genai.Client(api_key=self.api_key, http_options={"timeout": 60000})
        except TypeError:
            self._client = genai.Client(api_key=self.api_key)
        return self._client
    def generate_json(
        self,
        *,
        system: str,
        user: str,
        schema: dict[str, Any],
        temperature: float = 0.1,
    ) -> dict[str, Any]:
        """Send one prompt and return the parsed JSON object."""
        from google.genai import types
        client = self._sdk_client()
        config = types.GenerateContentConfig(
            temperature=temperature,
            system_instruction=system,
            response_mime_type="application/json",
            response_schema=schema,
        )
        try:
            response = client.models.generate_content(
                model=self.model,
                contents=user,
                config=config,
            )
        except Exception as exc:  # SDK raises a family of transport and API errors.
            logger.exception("Gemini request failed")
            message = str(exc).strip() or exc.__class__.__name__
            raise AIError(f"Gemini request failed: {message}") from exc
        text = getattr(response, "text", None) or ""
        if not text.strip():
            raise AIError("Gemini returned an empty response.")
        return parse_json_text(text)
