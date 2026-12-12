"""Draft voiceover with the Windows built-in speech engine (no download, works offline).

It is a *draft/timing* voice only. Quality is robotic, and Microsoft's terms for commercial use of system voices are
not something this app can verify, so the saved asset is marked rights=unknown with an explanatory note.
"""
import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from sqlalchemy.orm import Session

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


def make_voiceover(db: Session, storage: Storage, brand_id: str, text: str, title: str | None) -> Asset:
    text = (text or "").strip()
    if not text:
        raise UserError("Write the voiceover text first.")
    if len(text) > 3000:
        raise UserError("Voiceover text is limited to 3000 characters.")
    if not available():
        raise UserError("Draft voiceover uses the Windows speech engine and is only available on Windows.")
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
        with open(out, "rb") as fh:
            key, size, digest = storage.save(brand_id, ".wav", fh, 200_000_000)
    asset = Asset(brand_id=brand_id, kind="audio", original_name=f"{(title or 'Draft voiceover')[:80]}.wav", storage_key=key,
                  mime_type="audio/wav", size_bytes=size, sha256=digest, rights="unknown",
                  license_note="Generated with the Windows system voice. Use for drafts and timing; verify Microsoft's terms before using in paid/commercial ads.",
                  license_source="Windows built-in speech (System.Speech)", permitted_use="draft / timing only until verified",
                  notes=text[:500])
    try:
        db.add(asset)
        db.commit()
    except Exception:
        db.rollback()
        storage.delete(key)
        raise
    return asset
