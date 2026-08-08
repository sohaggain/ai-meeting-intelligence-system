"""
Transcription service.

Primary path: Zoom Cloud Recording transcripts (VTT) fetched via Zoom API
when a recording.completed webhook fires and "audio_transcript" is present.

Fallback path: if no Zoom transcript is available (e.g. manual audio
upload), transcribe via OpenAI Whisper API. This is an explicit,
config-gated fallback (TRANSCRIPTION_PROVIDER=openai_whisper) — the system
does not silently choose a transcription engine.
"""
import logging
import re

import httpx

from src.config import get_settings

logger = logging.getLogger(__name__)


def vtt_to_plain_text(vtt_content: str) -> str:
    """Strip WebVTT timing/cue metadata, returning plain speaker-labeled text."""
    lines = vtt_content.splitlines()
    text_lines = []
    timestamp_pattern = re.compile(r"^\d{2}:\d{2}:\d{2}[.,]\d{3}\s*-->")
    for line in lines:
        line = line.strip()
        if not line or line == "WEBVTT" or line.isdigit() or timestamp_pattern.match(line):
            continue
        text_lines.append(line)
    return "\n".join(text_lines)


async def fetch_zoom_transcript(download_url: str, access_token: str) -> str:
    """Download a Zoom cloud recording transcript (VTT) and convert to plain text."""
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.get(download_url, headers={"Authorization": f"Bearer {access_token}"})
        resp.raise_for_status()
        return vtt_to_plain_text(resp.text)


def transcribe_audio_whisper(audio_bytes: bytes, filename: str) -> str:
    """Fallback transcription via OpenAI Whisper API for uploaded audio files."""
    settings = get_settings()
    if settings.transcription_provider != "openai_whisper" or not settings.openai_api_key:
        raise RuntimeError(
            "Audio transcription requested but TRANSCRIPTION_PROVIDER/OPENAI_API_KEY not configured. "
            "Provide a transcript_text directly instead, or configure Whisper fallback."
        )
    resp = httpx.post(
        "https://api.openai.com/v1/audio/transcriptions",
        headers={"Authorization": f"Bearer {settings.openai_api_key}"},
        files={"file": (filename, audio_bytes)},
        data={"model": "whisper-1"},
        timeout=120,
    )
    resp.raise_for_status()
    return resp.json()["text"]
