"""Draft voiceover with the Windows built-in speech engine (no download, works offline).

It is a *draft/timing* voice only. Quality is robotic, and Microsoft's terms for commercial use of system voices are
not something this app can verify, so the saved asset is marked rights=unknown with an explanatory note.
"""
import base64
import io
import os
import wave
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

import httpx
from sqlalchemy.orm import Session

from ..config import get_settings

from ..models import Asset
from ..storage import Storage
from .render import UserError

_lock = threading.Lock()
# Static script: the text and output path travel via environment variables, never interpolated into code.
_PS = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
       "$s.SetOutputToWaveFile($env:BGS_TTS_OUT); "
       "$s.Speak([System.IO.File]::ReadAllText($env:BGS_TTS_TXT, [System.Text.Encoding]::UTF8)); $s.Dispose()")


def available() -> bool:
    return sys.platform == "win32"


def engines() -> dict:
    s = get_settings()
    return {"windows": {"ready": available(), "label": "Windows voice (free, robotic, drafts only)"},
            "gemini": {"ready": bool(s.gemini_api_key), "label": f"Gemini voice ({s.gemini_tts_model}); natural, uses your Gemini key"},
            "elevenlabs": {"ready": bool(s.elevenlabs_api_key and s.elevenlabs_voice_id),
                           "label": "ElevenLabs (best quality; free plan is NOT for commercial use)"}}


def _http() -> httpx.Client:    # a seam for tests
    return httpx.Client(timeout=120)


def _gemini_tts(text: str) -> tuple[bytes, str, str, str]:
    s = get_settings()
    if not s.gemini_api_key:
        raise UserError("Gemini voice needs GEMINI_API_KEY in backend/.env.")
    body = {"contents": [{"parts": [{"text": text}]}],
            "generationConfig": {"responseModalities": ["AUDIO"],
                                 "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": s.gemini_tts_voice}}}}}
    try:
        r = _http().post(f"https://generativelanguage.googleapis.com/v1beta/models/{s.gemini_tts_model}:generateContent", json=body,
                         headers={"x-goog-api-key": s.gemini_api_key})
    except httpx.HTTPError as e:
        raise UserError(f"Gemini voice failed: network error ({type(e).__name__}).")
    if r.status_code != 200:
        hint = "free-tier quota reached" if r.status_code == 429 else "check GEMINI_TTS_MODEL" if r.status_code == 404 else ""
        raise UserError(f"Gemini voice failed: HTTP {r.status_code} {hint}".strip())
    try:
        part = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]
        pcm = base64.b64decode(part["data"])
    except (KeyError, IndexError, ValueError, TypeError):
        raise UserError("Gemini voice returned no audio.")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(pcm)
    return (buf.getvalue(), ".wav", "Generated with Gemini text-to-speech (SynthID-watermarked).",
            "Google Gemini TTS; check the Gemini API terms for commercial use")


def _elevenlabs_tts(text: str) -> tuple[bytes, str, str, str]:
    s = get_settings()
    if not (s.elevenlabs_api_key and s.elevenlabs_voice_id):
        raise UserError("ElevenLabs needs ELEVENLABS_API_KEY and ELEVENLABS_VOICE_ID in backend/.env.")
    try:
        r = _http().post(f"https://api.elevenlabs.io/v1/text-to-speech/{s.elevenlabs_voice_id}", params={"output_format": "mp3_44100_128"},
                         json={"text": text, "model_id": s.elevenlabs_model}, headers={"xi-api-key": s.elevenlabs_api_key})
    except httpx.HTTPError as e:
        raise UserError(f"ElevenLabs failed: network error ({type(e).__name__}).")
    if r.status_code != 200 or len(r.content) < 100:
        hint = {401: "API key rejected", 402: "plan/credits issue", 404: "voice id not found", 422: "voice id or text rejected",
                429: "rate limit or quota reached"}.get(r.status_code, "")
        raise UserError(f"ElevenLabs failed: HTTP {r.status_code} {hint}".strip())
    return (r.content, ".mp3", "Generated with ElevenLabs. The free plan requires attribution and forbids commercial use; paid plans differ. Check your plan before using it in ads.",
            "ElevenLabs; depends on your plan")


def _windows_tts(text: str) -> tuple[bytes, str, str, str]:
    if not available():
        raise UserError("The Windows voice is only available on Windows.")
    with _lock, tempfile.TemporaryDirectory(prefix="bgs-tts-") as tmp:
        work = Path(tmp)
        (work / "in.txt").write_text(text, encoding="utf-8")
        env = {**os.environ, "BGS_TTS_TXT": str(work / "in.txt"), "BGS_TTS_OUT": str(work / "out.wav")}
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _PS], env=env, capture_output=True,
                               text=True, timeout=180)
        except (subprocess.TimeoutExpired, FileNotFoundError):
            raise UserError("The Windows speech engine did not respond.")
        out = work / "out.wav"
        if r.returncode != 0 or not out.exists() or out.stat().st_size < 100:
            raise UserError("The Windows speech engine could not create audio on this computer.")
        data = out.read_bytes()
    return (data, ".wav", "Generated with the Windows system voice. Use for drafts and timing; verify Microsoft's terms before using in paid/commercial ads.",
            "draft / timing only until verified")


_ENGINES = {"windows": (_windows_tts, "Windows built-in speech (System.Speech)"), "gemini": (_gemini_tts, "Google Gemini TTS"),
            "elevenlabs": (_elevenlabs_tts, "ElevenLabs")}


def make_voiceover(db: Session, storage: Storage, brand_id: str, text: str, title: str | None, engine: str = "windows") -> Asset:
    text = (text or "").strip()
    if not text:
        raise UserError("Write the voiceover text first.")
    if len(text) > 3000:
        raise UserError("Voiceover text is limited to 3000 characters.")
    if engine not in _ENGINES:
        raise UserError("Unknown voice engine.")
    fn, source = _ENGINES[engine]
    data, ext, note, permitted = fn(text)
    key, size, digest = storage.save(brand_id, ext, io.BytesIO(data), 200_000_000)
    mime = "audio/wav" if ext == ".wav" else "audio/mpeg"
    asset = Asset(brand_id=brand_id, kind="audio", original_name=f"{(title or 'Voiceover')[:80]}{ext}", storage_key=key,
                  mime_type=mime, size_bytes=size, sha256=digest, rights="unknown", license_note=note,
                  license_source=source, permitted_use=permitted, notes=text[:500])
    try:
        db.add(asset)
        db.commit()
    except Exception:
        db.rollback()
        storage.delete(key)
        raise
    return asset
