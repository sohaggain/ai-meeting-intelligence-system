"""
AI processing service — the ONLY component allowed to call Claude.

Design principle (LLM scope containment): Claude is strictly bounded to
extraction/classification. It never calls tools, never writes to Notion,
Jira, Asana, or Slack directly, and its output is always re-validated
through the MeetingAnalysis Pydantic model before any downstream service
is allowed to use it. If the model call fails, times out, or returns data
that fails validation, this function raises AIProcessingError and the
caller is responsible for failing the meeting closed (status=needs_review)
rather than guessing.
"""
import json
import logging
from pathlib import Path

import anthropic
from pydantic import ValidationError

from src.config import get_settings
from src.schemas import MeetingAnalysis

logger = logging.getLogger(__name__)

_PROMPT_DIR = Path(__file__).resolve().parent.parent.parent / "prompts"
SYSTEM_PROMPT = (_PROMPT_DIR / "system_prompt.txt").read_text()
EXTRACTION_TEMPLATE = (_PROMPT_DIR / "extraction_prompt_template.txt").read_text()


class AIProcessingError(Exception):
    """Raised when Claude fails to return a usable, schema-valid analysis."""


def _client() -> anthropic.Anthropic:
    settings = get_settings()
    return anthropic.Anthropic(api_key=settings.anthropic_api_key, timeout=settings.ai_request_timeout_seconds)


def analyze_transcript(transcript_text: str, title: str | None = None) -> MeetingAnalysis:
    settings = get_settings()
    client = _client()
    prompt = EXTRACTION_TEMPLATE.format(title=title or "Unknown", transcript=transcript_text[:100_000])

    last_error: Exception | None = None
    for attempt in range(1, settings.ai_max_retries + 2):
        try:
            response = client.messages.create(
                model=settings.claude_model,
                max_tokens=2000,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": prompt}],
            )
            raw_text = "".join(block.text for block in response.content if block.type == "text").strip()
            raw_text = raw_text.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            data = json.loads(raw_text)
            analysis = MeetingAnalysis.model_validate(data)
            return analysis
        except (anthropic.APIError, anthropic.APIConnectionError, anthropic.APITimeoutError) as exc:
            last_error = exc
            logger.warning("Claude API error on attempt %d: %s", attempt, exc)
        except (json.JSONDecodeError, ValidationError) as exc:
            last_error = exc
            logger.warning("Claude returned invalid/unparseable output on attempt %d: %s", attempt, exc)

    raise AIProcessingError(f"AI extraction failed after retries: {last_error}")
