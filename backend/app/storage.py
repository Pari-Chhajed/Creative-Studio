"""Storage abstraction. LocalStorage now; an S3/Supabase adapter can implement the same interface later."""
import hashlib
import os
import uuid
from pathlib import Path
from typing import BinaryIO, Protocol

from .config import get_settings

# extension -> (kind, mime). SVG/HTML deliberately excluded (script injection risk).
ALLOWED: dict[str, tuple[str, str]] = {
    ".jpg": ("image", "image/jpeg"), ".jpeg": ("image", "image/jpeg"), ".png": ("image", "image/png"),
    ".webp": ("image", "image/webp"), ".gif": ("image", "image/gif"),
    ".mp4": ("video", "video/mp4"), ".mov": ("video", "video/quicktime"), ".webm": ("video", "video/webm"),
    ".mp3": ("audio", "audio/mpeg"), ".wav": ("audio", "audio/wav"), ".m4a": ("audio", "audio/mp4"),
    ".pdf": ("document", "application/pdf"), ".txt": ("document", "text/plain"),
    ".md": ("document", "text/plain"), ".csv": ("document", "text/csv"),
    ".docx": ("document", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
}


class TooLarge(Exception):
    pass


class Storage(Protocol):
    def save(self, brand_id: str, ext: str, stream: BinaryIO, max_bytes: int) -> tuple[str, int, str]: ...
    def path(self, key: str) -> Path: ...
    def delete(self, key: str) -> None: ...


class LocalStorage:
    def __init__(self, root: Path):
        self.root = root.resolve()

    def save(self, brand_id: str, ext: str, stream: BinaryIO, max_bytes: int) -> tuple[str, int, str]:
        key = f"{brand_id}/{uuid.uuid4().hex}{ext}"
        target = self.path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        digest, size = hashlib.sha256(), 0
        try:
            with open(target, "wb") as out:
                while chunk := stream.read(1024 * 1024):
                    size += len(chunk)
                    if size > max_bytes:
                        raise TooLarge()
                    digest.update(chunk)
                    out.write(chunk)
        except BaseException:
            target.unlink(missing_ok=True)
            raise
        return key, size, digest.hexdigest()

    def path(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if self.root not in p.parents:  # blocks ../ traversal
            raise ValueError("invalid storage key")
        return p

    def delete(self, key: str) -> None:
        try:
            self.path(key).unlink(missing_ok=True)
        except (ValueError, OSError):
            pass


def get_storage() -> Storage:
    return LocalStorage(get_settings().storage_dir)
