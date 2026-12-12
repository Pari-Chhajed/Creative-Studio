# Claude Code instructions — Brand Growth Studio

Read this file and README.md before coding. Work in small, testable vertical slices. Inspect existing files before changing them. Do not replace the architecture without explaining why.

## Product
Local-first personal marketing studio for multiple brands. Initial pilots: Chhajed Silver Palace (silver jewellery) and the user's planner app. Product goal: brand knowledge, AI marketing roles, trend intelligence, original repeatable ad formats, scripts, reel production, app demos, audio planning, publishing workflow and analytics.

## User machine
Windows, 8 GB RAM, no NVIDIA GPU, local deployment. Keep the app light. Do not require Docker, Kubernetes, Redis, cloud database, or local LLM. Do not install Ollama or download large models by default. AI providers are optional adapters; API keys are supplied by user and kept server-side in .env. Offer manual fallbacks.

## Fixed architecture
- Frontend: Next.js App Router, React, TypeScript.
- Backend: FastAPI.
- ORM: SQLAlchemy; migrations: Alembic.
- Database: PostgreSQL is the target (local Postgres or Supabase via session pooler). SQLite is only a zero-config dev/test fallback. DECISION (user, 2026-12-11): wants Supabase/hosted Postgres, not SQLite as the real DB.
- Database URL from environment; no SQLite-only business logic.
- Media stored outside DB through an interface: LocalStorage first, S3-compatible later.
- FFmpeg optional for video/audio processing; invoke subprocess with argument arrays, never shell string concatenation.
- Start with simple Python workflow/service classes. Add LangGraph only when stateful multi-step orchestration is justified.
- AI provider interface with mock provider for tests. No provider hardcoded into business logic.
- No paid API, social publishing, account linking or destructive migration enabled by default.

## Portability is mandatory
1. Persistence through repositories/services and SQLAlchemy.
2. Configurable DATABASE_URL.
3. Alembic migration for each schema change.
4. Uploaded media stored outside DB; DB stores relative keys and metadata.
5. Versioned JSON export/import with UUIDs and timestamps.
6. pg_dump + JSON backup/restore instructions; PostgreSQL migration path must be tested against a real Postgres.
7. LocalStorage adapter now; S3Storage adapter later.
8. Never export secrets, API keys, passwords or OAuth tokens.
9. Test export/import round trips.
10. Never silently overwrite or delete user data.

## Product modules
Dashboard; My Brands; Brand Brain; AI Marketing Team (Marketing Director, Brand Intelligence, Trend Research, Creative Director, Scriptwriter, Production Director, Editor, Publishing Manager, Growth Analyst); Trend Intelligence; Creative Trend Lab; Reel Factory; Content Calendar; Audio Studio; Publishing Centre; Growth Analytics; Integrations/Settings.
These are logical roles/workflows, not separate paid subscriptions. Trend research must label source, date and confidence; do not claim access to all trending Instagram audio. Audio must distinguish popular/trending tracks from music licensed for commercial brand use. Publishing requires a supported professional account/API permission and user approval. Analytics must label unavailable metrics honestly.

## Brand truth and rights
- Jewellery product photos/videos are source of truth. Never change design, stone count, setting, proportions, finish or product identity. AI scenes are supporting visuals only.
- Planner app ads must use genuine screens and real features; never invent functionality.
- Use influencer footage/voice only with rights and consent; no impersonation or voice cloning without explicit permission.

## Engineering rules
Typed code, validation, useful errors, tests, responsive accessible UI, safe env handling, minimal dependencies. Never expose secrets in browser. After each phase report files changed, commands/tests run and limitations. If work is too large, finish the smallest working slice.

## Status
Phases 1-4 done (see README), plus editable content rules, revise loops and trend intelligence. Next: verify migrations on real Postgres/Supabase (user must put DATABASE_URL in backend/.env), then Phase 5 (Instagram official-API publishing with approval, comment-to-DM replies, no cold DMs) and Phase 6 (analytics). Security/deploy checklist: docs/CHECKLIST.md — never mark a phase done without reviewing it. Instagram: official Graph API only; NO cold DMs/mass messaging (policy + ban risk). Design for agents: docs/AGENTS.md. App must get authentication before any public deployment.

## Old immediate tasks (done)
1. Verify `/health` and brand CRUD.
2. Connect frontend brand list/create to API.
3. Add Alembic and initial migration before expanding schema.
4. Add tests for CRUD and backup export/import.
5. Then implement Brand Brain fields and local asset upload.
