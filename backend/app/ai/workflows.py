"""Workflow definitions. A workflow is a small state machine: given the steps so far, what is next?"""
import json
from dataclasses import dataclass, field

CONCEPT_SHAPE = ('{"concepts":[{"name":"","core_idea":"","first_frame_hook":"","audience_psychology":"","story":"",'
                 '"scenes":[{"n":1,"description":"","camera":"","duration_s":0}],"visual_identity":"","audio_identity":"",'
                 '"editing_blueprint":"","repeatability":"","test_hypothesis":""}],"missing_info":[]}')
SCRIPT_SHAPE = ('{"hooks":["","",""],"voiceover":"","scenes":[{"n":1,"shot":"","on_screen_text":"","voiceover":"","camera":"",'
                '"ai_scene_prompt":null,"source_asset_needed":""}],"subtitles":[""],"music":{"recommendation":"","licence_note":""},'
                '"sound_effects":[""],"editing_instructions":"","caption":"","hashtags":[""],"cta":"","format":"9:16","missing_info":[]}')
REVIEW_SHAPE = '{"verdict":"pass|revise","issues":[{"severity":"low|medium|high","where":"","problem":"","fix":""}],"restricted_claim_hits":[]}'
STRATEGY_SHAPE = ('{"summary":"","pillars":[{"name":"","description":""}],"plan_30_days":[{"week":1,"focus":"","content_ideas":[""]}],'
                  '"kpis":[""],"risks":[""],"missing_info":[]}')
PLAN_SHAPE = ('{"items":[{"date":"YYYY-MM-DD","title":"","content_type":"reel|post|carousel|story","idea":"","caption_draft":"",'
              '"hashtags":[""]}],"notes":""}')


@dataclass
class StepSpec:
    key: str
    kind: str            # llm | approval
    agent: str
    task: str = ""
    prompt: str = ""
    approval: dict = field(default_factory=dict)   # for kind=approval: {"title","options":[...],"allow_choice"}


@dataclass
class Field:
    key: str
    label: str
    type: str = "text"          # text | textarea | number | date | product
    required: bool = False
    default: str = ""
    max_len: int = 2000


def _out(steps, key):
    for s in reversed(steps):
        if s.key == key and s.status == "done":
            return s
    return None


def _brief(inp: dict) -> str:
    return "\n".join(f"{k}: {v}" for k, v in inp.items() if v and not k.startswith("_"))


class Workflow:
    key = ""
    title = ""
    description = ""
    fields: list[Field] = []
    agents: list[str] = []

    def validate(self, inp: dict) -> None:
        """Raise ValueError with a user-readable message for bad input."""

    def next(self, inp: dict, steps: list) -> StepSpec | None:  # pragma: no cover
        raise NotImplementedError

    def finish(self, inp: dict, steps: list) -> dict:
        """Returns {"outcome": str, "artifacts": [{kind,title,content}], "calendar": [item dicts]}."""
        return {"outcome": "completed", "artifacts": [], "calendar": []}


def _rejected(steps, key):
    s = _out(steps, key)
    return bool(s and (s.decision or {}).get("action") == "reject")


class ReelScript(Workflow):
    key = "reel_script"
    title = "Reel: concept → script"
    description = ("Creative Director proposes 3 original concepts → you pick one → Scriptwriter writes the full reel package → "
                   "Brand Guardian reviews (up to 2 revision rounds) → you approve the final script.")
    agents = ["creative_director", "scriptwriter", "brand_guardian"]
    fields = [Field("goal", "Goal of this reel", "textarea", True, max_len=1000),
              Field("product_id", "Featured product (optional)", "product"),
              Field("format_hint", "Format (e.g. product photos to video, influencer footage, app screen recording)", "text"),
              Field("notes", "Extra notes (occasion, offer, constraints)", "textarea")]

    def next(self, inp, steps):
        brief = _brief(inp) + (f"\nFEATURED PRODUCT: {inp['_product']}" if inp.get("_product") else "")
        if not _out(steps, "concepts"):
            return StepSpec("concepts", "llm", "creative_director", "concepts",
                            f"Create 3 ORIGINAL, repeatable reel concepts.\nBRIEF:\n{brief}\nReturn JSON shaped like:\n{CONCEPT_SHAPE}")
        concepts = (_out(steps, "concepts").output or {}).get("concepts") or []
        if not concepts:
            raise ValueError("The Creative Director returned no concepts.")
        if not _out(steps, "pick"):
            return StepSpec("pick", "approval", "you", approval={
                "title": "Pick the concept to turn into a script (or reject all)", "allow_choice": True,
                "options": [{"label": c.get("name", f"Concept {i + 1}"), "data": c} for i, c in enumerate(concepts)]})
        if _rejected(steps, "pick"):
            return None
        pick = _out(steps, "pick").decision or {}
        chosen = concepts[min(max(int(pick.get("choice") or 0), 0), len(concepts) - 1)]
        if not _out(steps, "script"):
            return StepSpec("script", "llm", "scriptwriter", "script",
                            f"Write the full reel package for this chosen concept.\nBRIEF:\n{brief}\nCONCEPT:\n{json.dumps(chosen)}\n"
                            f"Return JSON shaped like:\n{SCRIPT_SHAPE}")
        n_rev = sum(1 for s in steps if s.key.startswith("revise-") and s.status == "done")
        latest = _out(steps, f"revise-{n_rev}") if n_rev else _out(steps, "script")
        review = _out(steps, f"review-{n_rev + 1}")
        if not review:
            return StepSpec(f"review-{n_rev + 1}", "llm", "brand_guardian", "review",
                            f"Review this reel script for the brand.\nBRIEF:\n{brief}\n"
                            + ("REVISION NOTES: this is a revised draft.\n" if n_rev else "")
                            + f"SCRIPT:\n{json.dumps(latest.output)}\nReturn JSON shaped like:\n{REVIEW_SHAPE}")
        verdict = (review.output or {}).get("verdict")
        if verdict == "revise" and n_rev < 2:
            return StepSpec(f"revise-{n_rev + 1}", "llm", "scriptwriter", "script",
                            f"Revise the script to fix every issue below. Keep what works.\nISSUES:\n{json.dumps(review.output.get('issues'))}\n"
                            f"CURRENT SCRIPT:\n{json.dumps(latest.output)}\nReturn the full revised script as JSON shaped like:\n{SCRIPT_SHAPE}")
        if not _out(steps, "final"):
            unresolved = (review.output or {}).get("issues") if verdict == "revise" else []
            return StepSpec("final", "approval", "you", approval={
                "title": "Approve the final script" + (" — the Guardian still has open issues" if unresolved else ""),
                "allow_choice": False, "options": [{"label": "Final script", "data": latest.output}],
                "review": review.output})
        return None

    def finish(self, inp, steps):
        if _rejected(steps, "pick") or _rejected(steps, "final"):
            return {"outcome": "rejected by you", "artifacts": [], "calendar": []}
        fin = _out(steps, "final")
        script = fin.output["options"][0]["data"]
        pick = (_out(steps, "pick").decision or {})
        concepts = (_out(steps, "concepts").output or {}).get("concepts") or []
        chosen = concepts[min(max(int(pick.get("choice") or 0), 0), len(concepts) - 1)]
        title = f"Script: {chosen.get('name', 'Reel')}"[:200]
        return {"outcome": "script approved", "calendar": [],
                "artifacts": [{"kind": "script", "title": title, "content": {"concept": chosen, "script": script,
                                                                           "review": fin.output.get("review")}}]}


class BrandStrategy(Workflow):
    key = "brand_strategy"
    title = "Brand strategy (30 days)"
    description = "Marketing Director drafts pillars, a 30-day plan and KPIs from the Brand Brain → you approve."
    agents = ["marketing_director"]
    fields = [Field("focus", "Main business goal for the next 30 days", "textarea", True, max_len=1000),
              Field("notes", "Constraints (budget, team, capacity)", "textarea")]

    def next(self, inp, steps):
        if not _out(steps, "strategy"):
            return StepSpec("strategy", "llm", "marketing_director", "strategy",
                            f"Create a realistic 30-day marketing strategy.\nBRIEF:\n{_brief(inp)}\nReturn JSON shaped like:\n{STRATEGY_SHAPE}")
        if not _out(steps, "final"):
            return StepSpec("final", "approval", "you", approval={"title": "Approve this strategy?", "allow_choice": False,
                            "options": [{"label": "Strategy", "data": _out(steps, "strategy").output}]})
        return None

    def finish(self, inp, steps):
        if _rejected(steps, "final"):
            return {"outcome": "rejected by you", "artifacts": [], "calendar": []}
        return {"outcome": "strategy approved", "calendar": [], "artifacts": [
            {"kind": "strategy", "title": f"Strategy: {inp.get('focus', '')[:80]}", "content": _out(steps, "strategy").output}]}


class ContentPlan(Workflow):
    key = "content_plan"
    title = "Content calendar plan"
    description = "Occasion Planner proposes dated posts → you approve → they land in your Content Calendar as drafts."
    agents = ["occasion_planner"]
    fields = [Field("start_date", "Start date", "date", True), Field("days", "Number of days (7–60)", "number", True, "30"),
              Field("posts_per_week", "Posts per week (1–14)", "number", True, "3"),
              Field("focus", "Focus / campaign / occasion", "textarea")]

    def validate(self, inp):
        from datetime import date
        try:
            date.fromisoformat(inp["start_date"])
        except ValueError:
            raise ValueError("Start date must be a valid date.")
        if not 7 <= int(inp["days"]) <= 60:
            raise ValueError("Days must be between 7 and 60.")
        if not 1 <= int(inp["posts_per_week"]) <= 14:
            raise ValueError("Posts per week must be between 1 and 14.")

    def next(self, inp, steps):
        if not _out(steps, "plan"):
            return StepSpec("plan", "llm", "occasion_planner", "content_plan",
                            f"Plan content for the dates below. Verify festival dates yourself; if unsure, say so in notes.\n"
                            f"START_DATE: {inp.get('start_date')}\nDAYS: {inp.get('days')}\nPOSTS_PER_WEEK: {inp.get('posts_per_week')}\n"
                            f"FOCUS: {inp.get('focus', '')}\nReturn JSON shaped like:\n{PLAN_SHAPE}")
        if not _out(steps, "final"):
            return StepSpec("final", "approval", "you", approval={"title": "Add these to your calendar as drafts?", "allow_choice": False,
                            "options": [{"label": "Plan", "data": _out(steps, "plan").output}]})
        return None

    def finish(self, inp, steps):
        if _rejected(steps, "final"):
            return {"outcome": "rejected by you", "artifacts": [], "calendar": []}
        items = (_out(steps, "plan").output or {}).get("items") or []
        return {"outcome": f"{len(items)} calendar drafts created", "artifacts": [], "calendar": items}


WORKFLOWS: dict[str, Workflow] = {w.key: w for w in (ReelScript(), BrandStrategy(), ContentPlan())}
