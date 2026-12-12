# Brand Growth Studio
Personal, multi-brand AI marketing workspace. Runs on your PC now; designed to move to the cloud (GitHub -> hosted frontend/backend + Supabase) without a rewrite.

## Status
**Phase 1 (foundation) — done:** brand create/list/edit/delete/select, Alembic migrations, versioned JSON backup/restore, tests, Windows run scripts.
**Phase 2 (Brand Brain) — done:** per-brand profile (voice, audience, restricted claims…), product catalogue, competitors/reference ads/influencers (with consent notes), media library with rights tracking, search, and an "AI digest" preview. Uploads go to `backend/storage/` behind a storage interface (S3/Supabase Storage adapter later). Backup JSON (v2) covers all tables; media files must be copied separately.
**Phase 3 (AI team) — done:** provider interface (Gemini + mock), workflow engine with approval gates, 3 workflows (Reel concept→script with Critic loop, 30-day strategy, calendar plan), Content Calendar, token budgets. Add `GEMINI_API_KEY` to `backend/.env` for real AI; until then everything runs on a labelled MOCK provider. Interrupted runs show as failed with a Resume button.
**Creative control — done:** every approval step has **Revise** (your notes + a don't-repeat list, up to 6 rounds). Content rules are editable in Settings (global) and Brand Brain (per brand); only technical/honesty basics are fixed. **Trend Intelligence** stores dated, sourced, confidence-labelled observations; the live scan uses Gemini + Google Search (needs a key). **Market entry** workflow added.
**Phase 4 (Reel Factory) — done:** photos → 9:16 reel (blur-pad keeps the whole product, slow zoom, captions incl. Hindi), video → vertical (trim, fit, caption, audio mix), music ducking under voiceover, loudness normalisation, draft voiceover (Windows voice), SRT export, audio licence tracker (source + permitted use; unknown-rights audio is refused unless you confirm). Uses a bundled FFmpeg (`imageio-ffmpeg`): nothing to install. One render at a time.

**Phase 5 — done (backend + UI; first browser test is yours):**
- **Hand-offs to outside tools** (Veo/Flow, ElevenLabs, CapCut, Canva, Runway, any): the studio writes a ready brief from a saved script (voiceover text, scene prompts with a "don't alter the real product" guardrail), you do the step in that tool, upload the file back (stored with provenance + rights), and carry on. In Reel Factory and Audio Studio.
- **Voiceover engines:** Windows (draft), **Gemini voice** (same key), **ElevenLabs** (optional key + voice id). Saved as rights *unknown* with a licence note.
- **Live trend search without Gemini billing:** Tavily or Brave Search key (`TAVILY_API_KEY` / `BRAVE_API_KEY`); the model writes queries, results are fetched server-side, the answer cites them. Falls back to organising your own pasted notes.
- **Publishing Centre:** preflight checks, explicit Approve (editing withdraws it), publish Reels through Meta's official API, or "I posted it manually"; every attempt logged. **Instagram code is tested with mocks only and not yet verified on a live account.**
- **Reach Kit** (hashtags, timing assumptions, caption variants, WhatsApp/Story share kit, collab criteria, comment-keyword funnel) and **Comment Replies** drafts. No cold DMs or mass messaging, by design.
- Unlimited revise rounds (the token budget is the spend limit).
**Security + deployment checklist:** `docs/CHECKLIST.md` — review every phase.
Everything else in the sidebar is marked **Planned** and is not implemented. See `docs/AGENTS.md` for the multi-agent design.

**Phase 6 — done (Growth Analytics):** add your Instagram numbers per published post by hand (views, reach, likes, comments, saves, shares, profile visits, follows), or fetch them from Instagram's insights for posts published through the API (mock-tested, not verified on a live account). Missing numbers stay "n/a", never 0; engagement rate = (likes+comments+saves+shares)/reach and only when reach is known; groups under 5 posts are flagged "too few to trust". The **Growth Analyst** workflow reads only these recorded numbers and proposes small tests. Not available: audience demographics, competitor numbers, best-time-from-your-audience.

## Run (Windows, PowerShell, two terminals)
```powershell
.\run-backend.ps1     # creates venv, migrates DB, serves http://127.0.0.1:8000  (docs at /docs)
.\run-frontend.ps1    # serves http://localhost:3000
```
Prerequisites: Python 3.12 (3.11+ works), Node 20.9+. If scripts are blocked: `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`.

## Database
Set `DATABASE_URL` in `backend/.env`:
| Target | Value |
|---|---|
| Local PostgreSQL | `postgresql://postgres:PASSWORD@localhost:5432/brand_growth_studio` (create the empty database first) |
| Supabase | the **Session pooler** string from Project Settings → Database (the direct string is IPv6-only) |
| Nothing set | local SQLite file `backend/data/…db` — zero-setup fallback only, not the target |

Schema changes always go through Alembic: `cd backend; .\.venv\Scripts\python.exe -m alembic revision --autogenerate -m "msg"` then `... alembic upgrade head`.

## Backup, restore, migration
- UI: **Backup** / **Restore** buttons. CLI: `python -m app.cli export [file]`, `python -m app.cli import file.json`.
- Import is additive: existing UUIDs are skipped, never overwritten. Secrets are never exported.
- Move SQLite → Postgres/Supabase: point `DATABASE_URL` at the new DB, run `alembic upgrade head`, then `python -m app.cli import backup.json` (export first from the old DB). Check brand counts afterwards.
- Full Postgres dump: `pg_dump --no-owner --format=custom "<url>" > bgs.dump`.
- Media (later phases) is stored outside the DB and must be copied separately.

## Tests
```powershell
cd backend; .\.venv\Scripts\python.exe -m pytest -q
```
Tests use an in-memory database and never touch your real data.

## Deploying later
Backend: any Python host (Render, Railway, Fly) with `DATABASE_URL` and `CORS_ORIGINS` set; run `alembic upgrade head` on release. Frontend: Vercel/Netlify with `NEXT_PUBLIC_API_BASE_URL`. **Before going public, add authentication** — the API currently has none because it is local-only.
