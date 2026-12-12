# Security & deployment checklist (do NOT skip before going public)

Status key: [ ] todo · [x] done. Review this file at the end of every phase.

## Security (must be done before any public URL)
- [ ] Authentication on every API route (single-owner login; Supabase Auth or signed session). Today the API is OPEN — local only.
- [ ] CORS limited to the real frontend origin (already env-driven: `CORS_ORIGINS`).
- [ ] Secrets only in host env vars, never in git/browser. Rotate any key that was ever pasted into chat or a file.
- [ ] Supabase: enable RLS on all tables with no public policies (backend connects with DB role); never ship service_role key to browser.
- [ ] Rate limiting on login, upload, AI endpoints (cost + abuse control).
- [ ] Upload hardening: extension allow-list, size cap, no SVG/HTML, nosniff headers (done locally; re-verify with cloud storage).
- [ ] Per-run AI budget caps and global monthly cap; usage log.
- [ ] Instagram/Meta tokens encrypted at rest, least-privilege scopes, revocation button.
- [ ] Audit log for publish/approve/delete actions.
- [ ] Dependency audit (`pip-audit`, `npm audit`) + pinned versions.
- [x] Secrets never exported in backups; DB password hidden in logs.
- [x] Backups: versioned JSON, additive import (never overwrites).

## Deployment (later)
- [ ] GitHub repo (done: Pari-Chhajed/Creative-Studio) + CI running backend tests and frontend build.
- [ ] Supabase Postgres via Session pooler; `alembic upgrade head` on every release; take a backup first.
- [ ] Media -> Supabase Storage (S3 adapter) and copy existing local files.
- [ ] Backend host (Render/Railway/Fly) + frontend host (Vercel). Env: DATABASE_URL, CORS_ORIGINS, NEXT_PUBLIC_API_BASE_URL, AI/IG keys.
- [ ] Background jobs (video rendering) need a worker process or a host that supports it.
- [ ] Health check endpoint monitored; error logging.
- [ ] Domain + HTTPS.
- [ ] Restore drill: restore a backup into an empty Supabase project and verify counts.

## Instagram / Meta compliance (design rules)
- Official Graph API only; Business/Creator account linked to a Facebook Page; app review needed for some permissions.
- NO cold DMs / mass messaging / follow-unfollow / scraping. API allows replies only within 24h of a user message, or one private reply to a comment.
- Every publish and every outgoing message requires explicit approval; all attempts logged.
