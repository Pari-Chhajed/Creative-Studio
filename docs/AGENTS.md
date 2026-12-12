# Multi-agent system design (Phase 3+)

Goal: an n8n-style system where *workflows* chain *agents* and *tools*, run on a schedule or on demand, and stop for human approval before anything goes public.

## Build our own light engine (don't embed n8n)
n8n is heavy for an 8 GB PC, has its own database and a restrictive licence for products, and can't share our Brand Brain natively. We build a small engine inside the FastAPI backend and add a visual flow view (React Flow) later.

Core tables (each added with an Alembic migration): `workflow` (definition: ordered/branching steps as JSON), `run` (one execution, status, trigger), `run_step` (input, output, tokens, error, retries), `approval` (pending human decisions), `artifact` (scripts, concepts, media keys linked to brand + run).

Engine rules: steps are idempotent and retryable; every run is stored so you can inspect, resume or re-run from a step; **approval gates** are first-class steps; cost/token usage is logged per step; a per-run budget cap stops runaway spend; `mock` provider for tests.

Triggers: manual button, schedule (daily/weekly), webhook (e.g. new product photo uploaded), calendar date (festival minus N days).
Tools agents can call: LLM provider (Gemini first, swappable), web search (labelled source/date/confidence), Brand Brain retrieval, FFmpeg jobs, storage, Instagram Graph API (publishing only after approval).

## Agents (logical roles sharing one provider; each = system prompt + allowed tools + output schema)
From the brief: Marketing Director (plans, delegates), Brand Intelligence (maintains Brand Brain), Trend Research, Creative Director, Scriptwriter, Production Director, Video Editor, Publishing Manager, Growth Analyst.

Additions worth having:
| Agent | Why |
|---|---|
| **Brand Guardian / Critic** | Reviews every output against brand voice and the "never change the product" rules; sends work back with notes. Biggest quality lever. |
| **Rights & Compliance** | Checks music licence, influencer consent, jewellery claims ("pure silver" / hallmark wording), ad policy. Blocks publishing if unresolved. |
| **Occasion Planner** | Indian festival/wedding-season calendar (Dhanteras, Akshaya Tritiya, Raksha Bandhan, Diwali…) → campaign plans N weeks ahead. |
| **Hinglish/Hindi Localiser** | Captions, hooks, voiceover in Hindi/Hinglish/English variants. |
| **Competitor Watcher** | Tracks competitor public posts you paste/link; summarises angles (no scraping of private data). |
| **Offer & Pricing Strategist** | Festive offers, bundles, hook-offer pairing. |
| **Community Manager** | Drafts replies to comments/DMs/WhatsApp enquiries for your approval. |
| **A/B Experiment Designer** | Turns each concept into a test (hook A vs B), reads results, writes the learning back into Brand Brain. |
| **Product Shot Planner** | Shot lists and lighting for jewellery macro/hand shots; flags footage gaps before an influencer shoot. |

## Example workflow: "Weekly reel pipeline" (per brand)
Schedule → Occasion Planner + Trend Research (parallel) → Creative Director (3 concepts) → **you pick one** (approval) → Scriptwriter → Guardian review loop (max 2 rounds) → Rights check → Production Director (shot list / asset checklist) → Video Editor job (FFmpeg) → **you approve final cut** → Publishing Manager schedules → Growth Analyst pulls metrics after 48 h → learning saved to Brand Brain.

## Build order
1. Provider interface + mock + one real provider; Brand Brain retrieval (Phase 2).
2. Engine + `run`/`run_step` tables + one agent (Scriptwriter) end-to-end with a UI run viewer.
3. Add Critic loop and approval gates.
4. Add remaining agents one workflow at a time; FFmpeg jobs in Phase 4.

## Honest limits
Agents draft; you decide. No agent can see private social data or guarantee virality. Trend and audio findings are only as good as the sources you give or the search tool returns, and are labelled with source/date/confidence. Paid API usage stays off until you add a key.

## Update (creative control)
All approval steps support **Revise** with notes (up to 6 rounds, previously shown options are fed back as 'do not repeat'). Active agents now include Trend Research (live search via Gemini grounding). Workflows: reel_script, brand_strategy, content_plan, trend_scan, market_entry. Content rules are editable (Settings + per brand).

## Implemented so far (Phase 3)
Active agents: Marketing Director, Creative Director, Scriptwriter, Brand Guardian, Occasion Planner. Workflows: `reel_script`, `brand_strategy`, `content_plan`. Engine: `backend/app/ai/` (providers, agents, workflows, engine). Every run, step, prompt, output, decision and token count is stored. Not yet: scheduled/webhook triggers, parallel steps, web-search tool, remaining agents (they are shown as "Planned" in the UI).
