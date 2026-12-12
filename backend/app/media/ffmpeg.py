"""Thin, safe wrapper around ffmpeg. Arguments are always passed as a list (never through a shell)."""
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from ..config import get_settings


class FFmpegMissing(Exception):
    pass


class FFmpegFailed(Exception):
    def __init__(self, message: str, log_tail: str = ""):
        super().__init__(message)
        self.log_tail = log_tail


def find_ffmpeg() -> str:
    s = get_settings()
    if s.ffmpeg_path and Path(s.ffmpeg_path).exists():
        return s.ffmpeg_path
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if Path(exe).exists():
            return exe
    except Exception:
        pass
    found = shutil.which("ffmpeg")
    if found:
        return found
    raise FFmpegMissing("ffmpeg was not found. Run `pip install imageio-ffmpeg` in the backend venv, or set FFMPEG_PATH in backend/.env.")


@dataclass
class Probe:
    duration: float | None
    width: int | None
    height: int | None
    has_audio: bool
    has_video: bool


_DUR = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
_VID = re.compile(r"Video:.*?,\s*(\d{2,5})x(\d{2,5})")


def probe(path: Path) -> Probe:
    """Reads container info by asking ffmpeg to open the file (no separate ffprobe needed)."""
    r = subprocess.run([find_ffmpeg(), "-hide_banner", "-i", str(path)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=60)
    err = r.stderr
    d = _DUR.search(err)
    v = _VID.search(err)
    return Probe(duration=(int(d[1]) * 3600 + int(d[2]) * 60 + float(d[3])) if d else None,
                 width=int(v[1]) if v else None, height=int(v[2]) if v else None,
                 has_audio=" Audio:" in err, has_video=" Video:" in err)


def run(args: list[str], cwd: Path, timeout: int) -> str:
    """Runs ffmpeg; returns the stderr tail. Raises FFmpegFailed with a short, readable reason."""
    try:
        r = subprocess.run([find_ffmpeg(), "-y", "-hide_banner", "-loglevel", "warning", *args], cwd=str(cwd),
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        raise FFmpegFailed(f"Rendering took longer than {timeout} seconds and was stopped. Try fewer or shorter clips.")
    tail = (r.stderr or "")[-1500:]
    if r.returncode != 0:
        lines = [ln for ln in (r.stderr or "").splitlines() if ln.strip()]
        raise FFmpegFailed("FFmpeg could not render this: " + (lines[-1][:300] if lines else f"exit code {r.returncode}"), tail)
    return tail
