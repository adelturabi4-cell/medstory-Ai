"""Azure Neural Speech provider for MedStory. Credentials stay in the environment."""
from __future__ import annotations

import html
import io
import os
import wave
import winreg
from typing import Final

import numpy as np
import requests

REGION_ENV: Final = "AZURE_SPEECH_REGION"
KEY_ENV: Final = "AZURE_SPEECH_KEY"
DEFAULT_VOICE: Final = {"en": "en-US-AvaMultilingualNeural", "ar": "ar-SA-ZariyahNeural"}


def _read_user_environment(name: str) -> str:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Environment") as key:
        value = winreg.QueryValueEx(key, name)[0]
    return str(value).strip()


def credentials() -> tuple[str, str]:
    region = os.environ.get(REGION_ENV) or _read_user_environment(REGION_ENV)
    key = os.environ.get(KEY_ENV) or _read_user_environment(KEY_ENV)
    if not region or not key:
        raise RuntimeError("Azure Speech region or subscription key is not configured")
    return region, key


def configured() -> bool:
    try:
        credentials()
        return True
    except (OSError, FileNotFoundError, RuntimeError):
        return False


def voice_name(lang: str) -> str:
    if lang not in DEFAULT_VOICE:
        raise ValueError("Unsupported Azure Speech language")
    return os.environ.get(
        "MEDSTORY_AZURE_VOICE_EN" if lang == "en" else "MEDSTORY_AZURE_VOICE_AR",
        DEFAULT_VOICE[lang],
    ).strip()


def synthesize_pcm(text: str, lang: str) -> np.ndarray:
    """Synthesize text and return 48 kHz mono int16 samples."""
    if not text.strip() or '\ufffd' in text or (lang=='ar' and '??' in text):
        raise ValueError("Malformed speech input")
    region, key = credentials()
    locale = "en-US" if lang == "en" else "ar-SA"
    voice = voice_name(lang)
    prosody_rate = "-5%" if lang == "en" else "-8%"
    ssml = (
        '<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" '
        f'xml:lang="{locale}"><voice name="{html.escape(voice)}">'
        f'<prosody rate="{prosody_rate}" pitch="-2%">'
        f"{html.escape(text)}"
        "</prosody></voice></speak>"
    )
    response = requests.post(
        f"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1",
        headers={
            "Ocp-Apim-Subscription-Key": key,
            "Content-Type": "application/ssml+xml; charset=utf-8",
            "X-Microsoft-OutputFormat": "riff-48khz-16bit-mono-pcm",
            "User-Agent": "MedStoryAI/1.0 fictional narration",
        },
        data=ssml.encode("utf-8"),
        timeout=60,
    )
    if response.status_code != 200:
        raise RuntimeError(f"Azure Speech synthesis failed with HTTP {response.status_code}")
    with wave.open(io.BytesIO(response.content), "rb") as source:
        if source.getparams()[:3] != (1,2,48000):
            raise RuntimeError("Azure Speech returned an unexpected WAV format")
        count=source.getnframes()
        samples = np.frombuffer(source.readframes(count), dtype="<i2").copy()
    if len(samples)!=count or not samples.size or float(np.abs(samples.astype(float)).max()) < 100:
        raise RuntimeError("Azure Speech returned silent audio")
    return samples
