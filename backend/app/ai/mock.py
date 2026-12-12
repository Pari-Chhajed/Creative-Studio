"""Deterministic offline provider. Everything it writes is labelled MOCK so it can never be mistaken for real AI."""
import json
import re

from .providers import AIResult


def _brand(system: str) -> str:
    m = re.search(r"^BRAND: (.+?) \(", system, re.M)
    return m.group(1) if m else "the brand"


class MockProvider:
    name = "mock"
    is_mock = True

    def generate(self, task, system, prompt, *, json_mode=True, max_tokens=4096, search=False) -> AIResult:
        b = _brand(system)
        fn = getattr(self, f"_{task}", None)
        data = fn(b, prompt) if fn else {"note": f"MOCK: no canned answer for task '{task}'"}
        text = json.dumps(data, ensure_ascii=False)
        return AIResult(text, tokens_in=len(system + prompt) // 4, tokens_out=len(text) // 4,
                        sources=[{"title": "mock source (no real search)", "uri": "https://example.invalid/mock"}] if search else None)

    def _concepts(self, b, prompt):
        rnd = "R2 " if "USER FEEDBACK" in prompt else ""
        return {"concepts": [{
            "name": f"[MOCK] {rnd}Concept {i}", "core_idea": f"Placeholder idea {i} for {b}. Connect a real AI key for real concepts.",
            "first_frame_hook": "Close-up reveal in the first second", "audience_psychology": "Curiosity and desire",
            "story": "Problem -> reveal -> payoff", "scenes": [
                {"n": 1, "description": "Hook shot", "camera": "macro, slow push-in", "duration_s": 2},
                {"n": 2, "description": "Product in real use", "camera": "handheld", "duration_s": 6}],
            "visual_identity": "Brand colours, clean light", "audio_identity": "Original sound, soft sfx",
            "editing_blueprint": "Fast cut on beat, hold on payoff", "repeatability": "Reusable weekly format",
            "test_hypothesis": "Hook A beats hook B on 3-second retention"} for i in (1, 2, 3)], "missing_info": ["MOCK output"]}

    def _script(self, b, prompt):
        return {"hooks": ["[MOCK] Hook 1", "[MOCK] Hook 2", "[MOCK] Hook 3"], "voiceover": f"[MOCK] Voiceover for {b}.",
                "scenes": [{"n": 1, "shot": "Hero shot of the real product", "on_screen_text": "Meet it",
                            "voiceover": "[MOCK]", "camera": "macro", "ai_scene_prompt": None,
                            "source_asset_needed": "real product video"}],
                "subtitles": ["[MOCK] line 1"], "music": {"recommendation": "Royalty-free upbeat track (MOCK)",
                "licence_note": "Verify commercial licence before use"}, "sound_effects": ["soft whoosh"],
                "editing_instructions": "Cut on beat, 9:16", "caption": f"[MOCK] Caption for {b}",
                "hashtags": ["#mock"], "cta": "Visit the profile link", "format": "9:16", "missing_info": ["MOCK output"]}

    def _review(self, b, prompt):
        if "[[force-revise]]" in prompt and "REVISION NOTES" not in prompt:
            return {"verdict": "revise", "issues": [{"severity": "medium", "where": "hook", "problem": "[MOCK] too generic",
                                                     "fix": "make it specific"}], "restricted_claim_hits": []}
        return {"verdict": "pass", "issues": [], "restricted_claim_hits": []}

    def _trend_scan(self, b, prompt):
        return {"observations": [{"topic": f"[MOCK] Trend {i}", "kind": k, "summary": "Placeholder. Add a Gemini key for real, sourced trends.",
                                  "source_url": None, "observed_on": "2026-12-01", "confidence": "low"}
                                 for i, k in enumerate(("format", "hook", "audio"), 1)], "caveats": ["MOCK output, nothing was searched"]}

    def _market_entry(self, b, prompt):
        return {"market_snapshot": f"[MOCK] snapshot for {b}", "segments": ["placeholder segment"], "competitor_gaps": ["placeholder gap"],
                "channels": [{"name": "Instagram Reels", "why": "mock"}], "plan": [{"phase": "0-30 days", "actions": ["mock action"]}],
                "tests": ["mock test"], "risks": ["MOCK output"], "assumptions": ["nothing was researched"]}

    def _reach_kit(self, b, prompt):
        return {"hashtags": {"broad": ["#mock"], "niche": ["#mockniche"], "branded": ["#mockbrand"]},
                "posting_times": [{"slot": "evening 7-9pm", "why": "assumption to test"}],
                "caption_variants": [f"[MOCK] caption A for {b}", f"[MOCK] caption B for {b}"],
                "whatsapp_message": f"[MOCK] Hi! New from {b}. Sharing only because you asked to hear from us.",
                "story_ideas": ["poll: which design?"], "collab_criteria": ["micro creators in the niche who already like silver"],
                "collab_outreach_drafts": [{"for": "a creator you already follow", "message": "[MOCK] draft to send MANUALLY"}],
                "comment_funnel": {"keyword": "SILVER", "private_reply": "[MOCK] thanks! here is the catalogue link", "setup": "needs Instagram connected"},
                "assumptions": ["MOCK output"]}

    def _comment_replies(self, b, prompt):
        n = max(1, prompt.count("COMMENT "))
        return {"replies": [{"comment": f"[MOCK] comment {i + 1}", "reply": "[MOCK] Thank you!", "needs_human": i == 0,
                             "reason": "asks about price" if i == 0 else ""} for i in range(n)]}

    def _growth_review(self, b, prompt):
        return {"headline": f"[MOCK] review for {b}", "what_worked": [{"finding": "placeholder", "evidence": "n/a", "confidence": "low"}],
                "what_did_not": [], "tests_next": [{"hypothesis": "mock", "how_to_test": "mock", "metric": "saves", "sample_needed": "5 posts"}],
                "data_gaps": ["MOCK output"], "caution": "MOCK"}

    def _strategy(self, b, prompt):
        return {"summary": f"[MOCK] Strategy for {b}", "pillars": [{"name": "Proof", "description": "show real product"}],
                "plan_30_days": [{"week": 1, "focus": "Awareness", "content_ideas": ["intro reel"]}],
                "kpis": ["3-sec retention", "saves"], "risks": ["MOCK output only"], "missing_info": ["MOCK output"]}

    def _content_plan(self, b, prompt):
        m = re.search(r"START_DATE: (\d{4}-\d{2}-\d{2})", prompt)
        from datetime import date, timedelta
        d0 = date.fromisoformat(m.group(1)) if m else date.today()
        return {"items": [{"date": (d0 + timedelta(days=i * 2)).isoformat(), "title": f"[MOCK] Post {i + 1}",
                           "content_type": "reel" if i % 2 == 0 else "post", "idea": "placeholder",
                           "caption_draft": f"[MOCK] caption for {b}", "hashtags": ["#mock"]} for i in range(4)],
                "notes": "MOCK output"}
