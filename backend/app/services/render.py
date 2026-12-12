"""Reel Factory: validated render jobs built from the brand's own media library.

Rules baked in (from the brand brief):
- Product footage is never re-coloured or distorted. We only scale, letterbox/blur-pad or (optionally) crop, add
  captions and audio. The default fit is 'blur_pad', which keeps the WHOLE product visible.
- Audio must have a known right to be used. Unknown-rights audio is refused unless the owner explicitly confirms.
"""
import shutil
import tempfile
import textwrap
import threading
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import update
from sqlalchemy.orm import Session

from ..config import get_settings
from ..media import ffmpeg as ff
from ..models import Asset, RenderJob, utcnow
from ..storage import Storage

W, H, FPS = 1080, 1920, 30
_render_lock = threading.Lock()   # one render at a time keeps an 8 GB PC responsive
RIGHTS_ORDER = ["unknown", "influencer_permitted", "licensed", "owned"]  # most -> least restrictive


class UserError(Exception):
    """A problem with the request that the user can fix (becomes HTTP 422)."""


# ------------------------------------------------------------------ params
class _AudioMixin(BaseModel):
    music_asset_id: str | None = None
    voice_asset_id: str | None = None
    music_volume: float = Field(default=0.25, ge=0, le=1)
    voice_volume: float = Field(default=1.0, ge=0, le=2)
    confirm_audio_rights: bool = False


class PhotosToReel(_AudioMixin):
    image_asset_ids: list[str] = Field(min_length=1, max_length=30)
    seconds_per_image: float = Field(default=3.0, ge=1.0, le=8.0)
    captions: list[str] = Field(default_factory=list, max_length=30)
    motion: Literal["zoom", "none"] = "zoom"

    @field_validator("captions")
    @classmethod
    def _c(cls, v):
        return [(x or "").strip()[:140] for x in v]

    @model_validator(mode="after")
    def _len(self):
        if len(self.image_asset_ids) * self.seconds_per_image > 90:
            raise ValueError("The reel would be longer than 90 seconds. Use fewer images or fewer seconds each.")
        return self


class VideoToVertical(_AudioMixin):
    video_asset_id: str
    start_s: float = Field(default=0, ge=0)
    duration_s: float | None = Field(default=None, gt=0, le=90)
    fit: Literal["blur_pad", "crop"] = "blur_pad"
    caption: str | None = Field(default=None, max_length=140)
    keep_original_audio: bool = True
    original_volume: float = Field(default=1.0, ge=0, le=2)


KINDS = {"photos_to_reel": PhotosToReel, "video_to_vertical": VideoToVertical}


# ------------------------------------------------------------------ helpers
def find_font(text: str = "") -> Path | None:
    s = get_settings()
    cands = [Path(s.font_path)] if s.font_path else []
    non_latin = any(ord(c) > 0x024F for c in text)
    win = Path("C:/Windows/Fonts")
    cands += ([win / "Nirmala.ttc", win / "Nirmala.ttf", win / "NirmalaB.ttf"] if non_latin else []) + [
        win / "arial.ttf", win / "segoeui.ttf", Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")]
    return next((c for c in cands if c.exists()), None)


def _drawtext(label_in: str, label_out: str, txt_name: str, font_name: str) -> str:
    return (f"[{label_in}]drawtext=fontfile={font_name}:textfile={txt_name}:fontcolor=white:fontsize=56:line_spacing=10:"
            f"box=1:boxcolor=black@0.45:boxborderw=20:x=(w-text_w)/2:y=h*0.74[{label_out}]")


def _fit_graph(src: str, dst: str, fit: str, tag: str) -> str:
    """Scale to 1080x1920 without touching colour. blur_pad keeps the whole frame visible."""
    if fit == "crop":
        return f"[{src}]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,format=yuv420p[{dst}]"
    return (f"[{src}]split=2[bg{tag}][fg{tag}];[bg{tag}]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=40:8[b{tag}];"
            f"[fg{tag}]scale={W}:{H}:force_original_aspect_ratio=decrease[f{tag}];"
            f"[b{tag}][f{tag}]overlay=(W-w)/2:(H-h)/2,setsar=1,format=yuv420p[{dst}]")


def audio_graph(tracks: dict[str, tuple[int, float]], total: float) -> str | None:
    """tracks: role -> (input index, volume), roles: orig | music | voice. Ducks music/original under the voice."""
    if not tracks:
        return None
    t = f"{total:.3f}"
    parts, base = [], []
    for role in ("orig", "music"):
        if role in tracks:
            idx, vol = tracks[role]
            parts.append(f"[{idx}:a]volume={vol},aresample=48000,atrim=0:{t},asetpts=PTS-STARTPTS[{role}]")
            base.append(f"[{role}]")
    if len(base) > 1:
        parts.append(f"{''.join(base)}amix=inputs={len(base)}:duration=longest:normalize=0[base]")
        base = ["[base]"]
    tail = f"loudnorm=I=-14:TP=-1.5:LRA=11,afade=t=out:st={max(total - 0.8, 0):.3f}:d=0.8"
    if "voice" in tracks:
        idx, vol = tracks["voice"]
        parts.append(f"[{idx}:a]volume={vol},aresample=48000,apad,atrim=0:{t},asetpts=PTS-STARTPTS[voice]")
        if base:
            parts.append("[voice]asplit=2[v1][v2]")
            parts.append(f"{base[0]}[v1]sidechaincompress=threshold=0.04:ratio=10:attack=20:release=500[ducked]")
            parts.append(f"[ducked][v2]amix=inputs=2:duration=first:normalize=0,{tail}[aout]")
        else:
            parts.append(f"[voice]{tail}[aout]")
    else:
        parts.append(f"{base[0]}{tail}[aout]")
    return ";".join(parts)


# ------------------------------------------------------------------ planning
class Plan:
    def __init__(self):
        self.args: list[str] = []
        self.filter = ""
        self.total = 0.0
        self.warnings: list[str] = []
        self.rights = "owned"
        self.sources: list[str] = []


def _asset(db: Session, storage: Storage, brand_id: str, asset_id: str | None, kinds: tuple[str, ...], what: str) -> tuple[Asset, Path]:
    a = db.get(Asset, asset_id) if asset_id else None
    if not a or a.brand_id != brand_id:
        raise UserError(f"{what}: that file is not in this brand's media library.")
    if a.kind not in kinds:
        raise UserError(f"{what}: '{a.original_name}' is a {a.kind}, expected {' or '.join(kinds)}.")
    p = storage.path(a.storage_key)
    if not p.exists():
        raise UserError(f"{what}: the file '{a.original_name}' is missing from storage.")
    return a, p


def _worst(plan: Plan, rights: str) -> None:
    if RIGHTS_ORDER.index(rights) < RIGHTS_ORDER.index(plan.rights):
        plan.rights = rights


def _audio_inputs(db, storage, brand_id, params: _AudioMixin, plan: Plan, first_index: int, total: float) -> dict[str, tuple[int, float]]:
    tracks: dict[str, tuple[int, float]] = {}
    idx = first_index
    for role, aid, vol in (("music", params.music_asset_id, params.music_volume), ("voice", params.voice_asset_id, params.voice_volume)):
        if not aid:
            continue
        a, p = _asset(db, storage, brand_id, aid, ("audio",), f"{role.title()} audio")
        if a.rights == "unknown" and not params.confirm_audio_rights:
            raise UserError(f"'{a.original_name}' has unknown usage rights. Set its rights in the Audio Studio, or tick "
                            f"'I confirm I may use this audio'. Never assume a trending sound is licensed for brand ads.")
        if a.rights == "unknown":
            plan.warnings.append(f"Audio '{a.original_name}' was used on your confirmation; its licence is not recorded.")
        _worst(plan, a.rights)
        plan.sources.append(a.id)
        if role == "music":
            plan.args += ["-stream_loop", "-1"]
        plan.args += ["-i", str(p)]
        tracks[role] = (idx, vol)
        idx += 1
        if role == "voice":
            pr = ff.probe(p)
            if pr.duration and pr.duration > total + 0.5:
                plan.warnings.append(f"The voiceover ({pr.duration:.1f}s) is longer than the video ({total:.1f}s) and will be cut off.")
    return tracks


def plan_render(db: Session, storage: Storage, brand_id: str, kind: str, raw: dict, workdir: Path) -> Plan:
    model = KINDS.get(kind)
    if not model:
        raise UserError(f"Unknown render kind '{kind}'.")
    params = model.model_validate(raw)
    plan = Plan()
    if kind == "photos_to_reel":
        _plan_photos(db, storage, brand_id, params, plan, workdir)
    else:
        _plan_video(db, storage, brand_id, params, plan, workdir)
    return plan


def _caption_files(workdir: Path, texts: list[str], plan: Plan) -> tuple[str | None, list[str | None]]:
    """Writes caption text files (no escaping problems) and copies one font next to them. Returns (font_name, names)."""
    joined = " ".join(texts)
    if not any(t for t in texts):
        return None, [None] * len(texts)
    font = find_font(joined)
    if not font:
        plan.warnings.append("No usable font found on this computer, so captions were skipped. Set FONT_PATH in backend/.env.")
        return None, [None] * len(texts)
    shutil.copy(font, workdir / "font.ttf")
    names: list[str | None] = []
    for i, t in enumerate(texts):
        if t:
            (workdir / f"cap{i}.txt").write_bytes("\n".join(textwrap.wrap(t, 24)).encode("utf-8"))  # bytes: no \r\n on Windows
            names.append(f"cap{i}.txt")
        else:
            names.append(None)
    return "font.ttf", names


def _plan_photos(db, storage, brand_id, p: PhotosToReel, plan: Plan, workdir: Path) -> None:
    n = len(p.image_asset_ids)
    per = p.seconds_per_image
    plan.total = n * per
    frames = max(int(per * FPS), 2)
    caps = (p.captions + [""] * n)[:n]
    font, cap_names = _caption_files(workdir, caps, plan)
    chains = []
    for i, aid in enumerate(p.image_asset_ids):
        a, path = _asset(db, storage, brand_id, aid, ("image",), f"Image {i + 1}")
        _worst(plan, a.rights)
        if a.rights == "unknown":
            plan.warnings.append(f"'{a.original_name}' has unknown rights.")
        plan.sources.append(a.id)
        plan.args += ["-i", str(path)]
        chains.append(_fit_graph(f"{i}:v", f"c{i}", "blur_pad", str(i)))
        zsrc = f"c{i}"
        if p.motion == "zoom":
            inc = 0.08 / frames
            chains.append(f"[c{i}]zoompan=z='min(zoom+{inc:.6f},1.08)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={FPS}[z{i}]")
            zsrc = f"z{i}"
        else:
            chains.append(f"[{zsrc}]loop=loop={frames}:size=1:start=0,setpts=N/({FPS}*TB),trim=end_frame={frames},setpts=PTS-STARTPTS[z{i}]")
            zsrc = f"z{i}"
        if cap_names[i] and font:
            chains.append(_drawtext(zsrc, f"v{i}", cap_names[i], font))
        else:
            chains.append(f"[{zsrc}]null[v{i}]")
    chains.append("".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0,fade=t=out:st={max(plan.total - 0.4, 0):.2f}:d=0.4,format=yuv420p[vout]")
    tracks = _audio_inputs(db, storage, brand_id, p, plan, n, plan.total)
    ag = audio_graph(tracks, plan.total)
    plan.filter = ";".join(chains + ([ag] if ag else []))


def _plan_video(db, storage, brand_id, p: VideoToVertical, plan: Plan, workdir: Path) -> None:
    a, path = _asset(db, storage, brand_id, p.video_asset_id, ("video",), "Video")
    _worst(plan, a.rights)
    if a.rights == "unknown":
        plan.warnings.append(f"'{a.original_name}' has unknown rights.")
    if a.rights == "influencer_permitted":
        plan.warnings.append("Influencer footage: keep the written consent on file and respect its terms.")
    plan.sources.append(a.id)
    info = ff.probe(path)
    if not info.has_video:
        raise UserError(f"'{a.original_name}' does not look like a playable video.")
    avail = (info.duration or 0) - p.start_s
    if info.duration is not None and avail <= 0.5:
        raise UserError(f"Start time ({p.start_s}s) is beyond the end of the video ({info.duration:.1f}s).")
    dur = min(p.duration_s or avail or 90, avail if info.duration is not None else 90, 90)
    plan.total = round(dur, 3)
    plan.args += ["-ss", f"{p.start_s}", "-t", f"{plan.total}", "-i", str(path)]
    chains = [_fit_graph("0:v", "c", p.fit, "x")]
    font, names = _caption_files(workdir, [p.caption or ""], plan)
    chains.append(_drawtext("c", "vout", names[0], font) if names[0] and font else "[c]null[vout]")
    tracks: dict[str, tuple[int, float]] = {}
    if p.keep_original_audio and info.has_audio:
        tracks["orig"] = (0, p.original_volume)
    extra = _audio_inputs(db, storage, brand_id, p, plan, 1, plan.total)
    tracks.update(extra)
    ag = audio_graph(tracks, plan.total)
    plan.filter = ";".join(chains + ([ag] if ag else []))


def output_args(plan: Plan, out_name: str) -> list[str]:
    has_audio = "[aout]" in plan.filter
    return ["-filter_complex", plan.filter, "-map", "[vout]", *(["-map", "[aout]"] if has_audio else []),
            "-t", f"{plan.total:.3f}", "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
            "-pix_fmt", "yuv420p", "-threads", "2", "-movflags", "+faststart",
            *(["-c:a", "aac", "-b:a", "160k"] if has_audio else ["-an"]), out_name]


# ------------------------------------------------------------------ job lifecycle
def create_job(db: Session, storage: Storage, brand_id: str, kind: str, title: str | None, raw: dict) -> RenderJob:
    """Validates everything up front (so errors are immediate), then stores a queued job."""
    with tempfile.TemporaryDirectory(prefix="bgs-plan-") as tmp:
        plan_render(db, storage, brand_id, kind, raw, Path(tmp))      # raises UserError / ValidationError
    ff.find_ffmpeg()
    job = RenderJob(brand_id=brand_id, kind=kind, title=(title or kind.replace("_", " ").title())[:200], status="queued", params=raw)
    db.add(job)
    db.commit()
    return job


def run_job(session_factory, job_id: str, storage: Storage) -> None:
    with _render_lock:
        with session_factory() as db:
            claimed = db.execute(update(RenderJob).where(RenderJob.id == job_id, RenderJob.status == "queued").values(status="running")).rowcount
            db.commit()
            if claimed != 1:
                return
            job = db.get(RenderJob, job_id)
            try:
                _execute(db, storage, job)
            except Exception as exc:  # never leave a job stuck in 'running'
                db.rollback()
                job = db.get(RenderJob, job_id)
                job.status, job.finished_at = "failed", utcnow()
                if isinstance(exc, ff.FFmpegFailed):
                    job.error, job.log_tail = str(exc), exc.log_tail
                elif isinstance(exc, UserError):
                    job.error = str(exc)
                else:
                    job.error = f"Unexpected error: {type(exc).__name__}: {exc}"[:500]
                db.commit()


def _execute(db: Session, storage: Storage, job: RenderJob) -> None:
    with tempfile.TemporaryDirectory(prefix="bgs-render-") as tmp:
        work = Path(tmp)
        plan = plan_render(db, storage, job.brand_id, job.kind, job.params, work)
        ff.run([*plan.args, *output_args(plan, "out.mp4")], work, get_settings().render_timeout_s)
        out = work / "out.mp4"
        if not out.exists() or out.stat().st_size == 0:
            raise ff.FFmpegFailed("FFmpeg finished but produced no video.")
        with open(out, "rb") as fh:
            key, size, digest = storage.save(job.brand_id, ".mp4", fh, get_settings().max_upload_bytes)
    asset = Asset(brand_id=job.brand_id, kind="video", original_name=f"{job.title}.mp4"[:255], storage_key=key, mime_type="video/mp4",
                  size_bytes=size, sha256=digest, rights=plan.rights, notes=f"Rendered by Reel Factory ({job.kind}), {plan.total:.1f}s, 1080x1920",
                  license_note=f"Derived from {len(plan.sources)} library file(s); rights = most restrictive input.")
    try:
        db.add(asset)
        db.flush()
        job.output_asset_id, job.warnings, job.status, job.finished_at = asset.id, plan.warnings, "done", utcnow()
        db.commit()
    except Exception:
        db.rollback()
        storage.delete(key)
        raise


# ------------------------------------------------------------------ SRT
def srt_from_script(script: dict, seconds_each: float = 3.0) -> str:
    """Subtitles from an approved script: its `subtitles` list, else on-screen text / voiceover per scene."""
    lines = [str(x).strip() for x in (script.get("subtitles") or []) if str(x).strip()]
    if not lines:
        for sc in script.get("scenes") or []:
            t = (sc.get("on_screen_text") or sc.get("voiceover") or "").strip()
            if t:
                lines.append(t)
    if not lines:
        raise UserError("This script has no subtitle text or scene text to export.")

    def ts(sec: float) -> str:
        ms = int(round(sec * 1000))
        return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"
    return "\n".join(f"{i}\n{ts((i - 1) * seconds_each)} --> {ts(i * seconds_each - 0.1)}\n{t}\n" for i, t in enumerate(lines, 1))
