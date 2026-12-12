# Security & deployment checklist (do NOT skip before going public)

Status key: [ ] todo · [x] done. Review this file at the end of every phase.

## Security (must be done before any public URL)
- [ ] Authentication on every API route (single-owner login; Supabase Auth or signed session). Today the API is OPEN — local only.
- [ ] CORS limited to the real frontend origin (already env-driven: `CORS_ORIGINS`).
- [ ] Secrets only in host env vars, never in git/browser. Rotate any key that was ever pasted into chat or a file.
- [ ] Supabase: enable RLS on all tables with no public policies (backend connects with DB role); never ship service_role key to browser.
- [ ] Rate limiting on login, upload, AI endpoints (cost + abuse control).
- [ ] Upload hardening: extension allow-list, size cap, no SVG/HTML, nosniff headers (done locally; re-verify with cloud storage).
- [x] Per-run AI token cap and monthly token budget (enforced in engine, tested). - [ ] Add per-IP rate limiting.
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

## Added in Phase 4 / creative control
- [x] FFmpeg is only ever called with argument lists (never a shell); caption text goes through files, not filter strings; tested.
- [x] Render inputs must come from the brand's own library; unknown-rights audio refused unless confirmed.
- [x] Editable content rules cannot remove the fixed rules (JSON-only, honesty, no impersonation) — tested.
- [ ] Draft voiceover uses the Windows engine (Windows-only; licence unverifiable -> marked 'unknown'). Replace with a licensed TTS provider if used commercially.
- [ ] Rendering runs in-process (one at a time). On a cloud host use a worker/queue and cloud storage; set a disk quota.
- [ ] Live trend search sends the question (and brand context) to Google. Review what the Brand Brain contains before enabling on the free tier.
- [ ] Rules editing has no auth today (single local user). Add auth before deploying.

## Added in Phase 3
- [ ] Prompt-injection review: Brand Brain text (user-written) and future web/trend inputs reach prompts; agents never get tools that can publish or delete without approval (true today).
- [ ] AI keys: Gemini key lives only in backend/.env; rotate if ever shared. Free-tier data-use notice is shown in the UI.
- [ ] Background runs need a worker/host that keeps the process alive when deployed (currently FastAPI background tasks; restart => run marked failed + Resume).

## Added in Phase 5
- [x] Publishing needs explicit Approve; editing an approved post withdraws approval; no endpoint can set approved/published through a normal edit; all attempts logged (tested).
- [x] Instagram/Tavily/Brave/ElevenLabs/Gemini keys are read only from backend/.env, sent in headers, never stored in the DB, backups or error messages (tested).
- [ ] Instagram publishing is NOT verified against a live account. Test with a throwaway Business account first; token is short-lived unless exchanged for a long-lived one. Add a token-expiry reminder.
- [ ] Meta app: development mode works for your own accounts; app review needed before other users connect.
- [ ] Hand-off results come back as rights 'unknown' unless you choose otherwise; check each tool's plan terms (ElevenLabs free = no commercial use; Veo/Flow plan limits).
- [ ] Web search sends only model-written queries (not Brand Brain text) to Tavily/Brave; free quotas apply. Review queries in the run's "Audit" view.
- [ ] Reach tools never send messages. Outreach drafts are copy-paste for people you already know or who opted in. Keep it that way.
- [ ] Media still lives in backend/storage (local). Move to Supabase Storage / S3 before deploying, and set PUBLIC_MEDIA_BASE_URL only then.

## Added in Phase 6
- [x] Analytics never turns missing data into zero; small samples are labelled; the AI is told to use only recorded numbers (tested).
- [ ] Instagram insights fetch is unverified on a live account; metric names/permissions (instagram_manage_insights) may need adjusting.
- [ ] Numbers are snapshots you add; there is no scheduled auto-fetch yet (add a job/cron after deployment, respecting rate limits).
- [ ] No auth yet: before any public deployment anyone with the URL could read analytics and publish. Authentication is the next hard requirement.
