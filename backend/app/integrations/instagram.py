"""Instagram publishing through Meta's OFFICIAL Graph API (Reels, resumable upload from this computer).

NOT VERIFIED against a live Instagram account yet: the flow follows Meta's documented steps and is covered by mock-transport
tests only. Needs an Instagram professional (Business/Creator) account and an access token with content-publish permission.
Tokens are read from backend/.env, sent only in headers, and never stored in the database or shown in errors.
No scheduling via API, no DMs, no follows: publishing is always one explicit, approved post.
"""
import time
from pathlib import Path

import httpx

from ..config import get_settings


class InstagramError(Exception):
    """Safe-to-display failure."""


def configured() -> bool:
    s = get_settings()
    return bool(s.ig_user_id and s.ig_access_token)


def _err(r: httpx.Response, step: str) -> InstagramError:
    try:
        e = r.json().get("error", {})
        msg, code = str(e.get("message", ""))[:250], e.get("code")
    except ValueError:
        msg, code = "", None
    hint = {190: "the access token is invalid or expired; create a new one", 10: "the app lacks permission (instagram_content_publish)",
            4: "Instagram rate limit reached; try later", 9: "Instagram rate limit reached; try later"}.get(code, "")
    return InstagramError(f"Instagram {step} failed (HTTP {r.status_code}{', code ' + str(code) if code else ''}): {hint or msg}".strip())


class InstagramClient:
    def __init__(self, client: httpx.Client | None = None, sleep=time.sleep, poll_seconds: int = 300):
        self.s = get_settings()
        if not configured():
            raise InstagramError("Instagram is not connected: set IG_USER_ID and IG_ACCESS_TOKEN in backend/.env.")
        self.c = client or httpx.Client(timeout=300)
        self.sleep, self.poll_seconds = sleep, poll_seconds
        self._auth = {"Authorization": f"Bearer {self.s.ig_access_token}"}

    def check(self) -> dict:
        try:
            r = self.c.get(f"{self.s.ig_graph_base}/{self.s.ig_user_id}", params={"fields": "username,account_type"}, headers=self._auth)
        except httpx.HTTPError as e:
            raise InstagramError(f"Could not reach Instagram ({type(e).__name__}).")
        if r.status_code != 200:
            raise _err(r, "connection test")
        return r.json()

    def media_insights(self, media_id: str) -> dict[str, int]:
        """Reads a published Reel's numbers. Returns only what Instagram actually returned (others stay unavailable)."""
        try:
            r = self.c.get(f"{self.s.ig_graph_base}/{media_id}/insights", headers=self._auth,
                           params={"metric": "views,reach,likes,comments,saved,shares"})
        except httpx.HTTPError as e:
            raise InstagramError(f"Could not reach Instagram ({type(e).__name__}).")
        if r.status_code != 200:
            raise _err(r, "insights")
        out: dict[str, int] = {}
        names = {"saved": "saves"}
        for m in r.json().get("data", []):
            v = (m.get("values") or [{}])[0].get("value", (m.get("total_value") or {}).get("value"))
            if isinstance(v, int) and v >= 0:
                out[names.get(m.get("name"), m.get("name"))] = v
        return out

    def publish_reel(self, video: Path, caption: str, share_to_feed: bool = True) -> tuple[str, str | None]:
        """Returns (media_id, permalink)."""
        s, size = self.s, video.stat().st_size
        try:
            r = self.c.post(f"{s.ig_graph_base}/{s.ig_user_id}/media", headers=self._auth,
                            data={"media_type": "REELS", "upload_type": "resumable", "caption": caption,
                                  "share_to_feed": "true" if share_to_feed else "false"})
            if r.status_code != 200:
                raise _err(r, "container creation")
            container = r.json().get("id")
            if not container:
                raise InstagramError("Instagram did not return a container id.")
            with open(video, "rb") as fh:
                up = self.c.post(f"{s.ig_upload_base}/{container}", content=fh.read(),
                                 headers={"Authorization": f"OAuth {s.ig_access_token}", "offset": "0", "file_size": str(size)})
            if up.status_code != 200:
                raise _err(up, "video upload")
            waited = 0
            while True:
                st = self.c.get(f"{s.ig_graph_base}/{container}", params={"fields": "status_code,status"}, headers=self._auth)
                if st.status_code != 200:
                    raise _err(st, "status check")
                code = st.json().get("status_code")
                if code == "FINISHED":
                    break
                if code in ("ERROR", "EXPIRED"):
                    raise InstagramError(f"Instagram could not process the video ({code}): {str(st.json().get('status', ''))[:200]}")
                if waited >= self.poll_seconds:
                    raise InstagramError("Instagram is still processing the video. Check the account later before retrying (avoid double posting).")
                self.sleep(5); waited += 5
            pub = self.c.post(f"{s.ig_graph_base}/{s.ig_user_id}/media_publish", headers=self._auth, data={"creation_id": container})
            if pub.status_code != 200:
                raise _err(pub, "publish")
            media_id = pub.json().get("id")
            link = None
            pl = self.c.get(f"{s.ig_graph_base}/{media_id}", params={"fields": "permalink"}, headers=self._auth)
            if pl.status_code == 200:
                link = pl.json().get("permalink")
            return str(media_id), link
        except httpx.HTTPError as e:
            raise InstagramError(f"Network problem while talking to Instagram ({type(e).__name__}). Check the account before retrying.")
