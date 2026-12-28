"""Обычный прогон Claude Code: `No verified host capabilities` не останавливает агента, прочие причины — да."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, "skills", "shopfloor")
sys.path.insert(0, os.path.join(SKILL, "tools"))
import model_router  # noqa: E402

REASON = "No verified host capabilities"
RULE = ("**Ordinary Claude Code run only:** router answer `blocked` with exactly `" + REASON + "` → launch the agent, "
        "passing that answer's `model` and `effort` in the call. Any other `blocked` reason = no spawn; strict runs, "
        "Codex, the Fable/Astra ban and Opus approval are unchanged.")
PHASES = ("3-spec", "5-subagents", "6-review", "8-final")
WITH_RULE = (["SKILL.md"] + ["phases/%s.md" % n for n in PHASES] + ["phases/short/%s.md" % n for n in PHASES])
SCORES = dict.fromkeys(model_router.WEIGHTS, 0)


def skill_texts():
    for folder, _, names in os.walk(SKILL):
        for name in names:
            if name.endswith(".md"):
                path = os.path.join(folder, name)
                with open(path, encoding="utf-8") as f:
                    yield os.path.relpath(path, SKILL).replace(os.sep, "/"), f.read()


class BlockedRouteRule(unittest.TestCase):
    def test_the_rule_is_word_for_word_the_same_everywhere(self):
        texts = dict(skill_texts())
        for name in WITH_RULE:
            self.assertEqual(texts[name].count(RULE), 1, name)
        with open(os.path.join(ROOT, "docs", "shopfloor", "model-routing.md"), encoding="utf-8") as f:
            self.assertEqual(f.read().count(RULE), 1)

    def test_no_other_skill_text_speaks_of_this_reason(self):
        """Второй вариант правила, а с ним строгий прогон и Codex, сюда не попадают."""
        named = sorted(name for name, text in skill_texts() if REASON in text)
        self.assertEqual(named, sorted(WITH_RULE))

    def test_the_router_gives_exactly_this_reason_with_a_model_and_effort(self):
        route = model_router.choose_route("anthropic", SCORES)
        self.assertEqual((route["status"], route["error"]), ("blocked", REASON))
        self.assertTrue(route["model"] and route["effort"])

    def test_other_reasons_stay_different(self):
        models = {m: ["low", "medium", "high"] for m in ("haiku", "sonnet")}
        for bad in ({}, {"provider": "openai"}, {"provider": "anthropic", "models": {}},
                    {"provider": "anthropic", "models": models, "model_selection": False}):
            route = model_router.choose_route("anthropic", SCORES, capabilities=bad)
            self.assertEqual(route["status"], "blocked", bad)
            self.assertNotEqual(route["error"], REASON, bad)


if __name__ == "__main__":
    unittest.main()
