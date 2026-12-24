"""R06: обычный путь навыка короче — режимы вынесены дословно, указатели на месте."""
import hashlib
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, "skills", "shopfloor")

# Обычный прогон на Claude Code читает эти файлы (без audit, 5-host-codex, 0-resume, rationalizations, 2-adversarial и вынесенных).
NORMAL_PATH = (["SKILL.md"]
               + ["phases/%s.md" % n for n in ("0-modes", "0-preflight", "0-memory", "0-instruments", "1-manifest",
                                               "2-briefing", "3-spec", "4-plan", "5-subagents", "5-host-claude",
                                               "5-repair", "6-review", "8-final", "9-memory")]
               + ["prompts/executor.md", "prompts/review.md"])
# Фактический размер после переноса (окончания строк LF) + 5 %; до переноса было 191 540 байт.
# 194500 → 196000: правило о `No verified host capabilities` дословно в пяти файлах (test_blocked_route_rule.py).
# 196000 → 197200: правило «не подтверждено приёмщиком — не `matched`» в 8-final.md.
NORMAL_PATH_LIMIT = 197200

# Файл-получатель -> основной файл фазы, который обязан на него ссылаться.
EXTRACTED = {"4-plan-strict.md": "4-plan.md", "4-plan-opus.md": "4-plan.md",
             "5-strict.md": "5-subagents.md", "5-sequential-host.md": "5-subagents.md"}

# (файл, sha256 строки, её начало): строки, вынесенные из 4-plan.md и 5-subagents.md версии до таска; имена — новые (docs/adr/0037).
MOVED_LINES = [
    ('4-plan-strict.md', '8221e669f88056bbe1514a5fce576976d62c506a5c639952a2dd320db9e0ce0c', '- The applied route is an authorized **c'),
    ('4-plan-strict.md', 'beb00227264636af196b42ed906a1f7d32044aa21d977ddc6c0263216b21385c', '## Strict Claude Code run — register the'),
    ('4-plan-strict.md', '481fe8d04dd9bfc52886d8b4dcb787835253a84831b5a0fb2755cf71120fadfc', 'Claude Code reads `.claude/agents/` and '),
    ('4-plan-strict.md', '7fe5cac930a655d87e3cdeb416d34fce60380dd146bf97987328bf3c2d87a6bb', '1. Write `.shopfloor/model-capabilities.'),
    ('4-plan-strict.md', '7d90d437ea8fe8a1838f2b52e601798f14235613adc3f423545215d1d195d362', '2. Both hooks: `python3 .shopfloor/claud'),
    ('4-plan-strict.md', '5be85912698963684d69165367f27753447639d791336e6ee288f74eafb99506', '3. No new commit — `.claude/` and the ro'),
    ('4-plan-strict.md', 'dcd7b12e2e92507104fc2fefc9864efbb4ef71cd6e7cabd1e0edf491e47b4add', '   «Агенты сборки зарегистрированы, но C'),
    ('4-plan-strict.md', '34f5cb87527f8f7fbd6e6e95091c9c200a35efe0c923d2decd742b99983533bf', 'In every mode, full included, this is a '),
    ('4-plan-opus.md', '5a4a02bffbb6cf493918ffc3eb4e9eef9c26d6fe573154d4841f9f4357b39627', "- **Opus is the user's call, never the r"),
    ('5-sequential-host.md', 'd74433e43b9dd70d5a25e6a4bfdd1cec64dd82ffb96910b3b0870d63214a9cfe', '**Explicit R03 exception when native nam'),
    ('5-strict.md', 'd5c8a6efaad721644e143e42f6e76fb12fff8a50610de17126a91b296b99e2a0', '**Strict isolated test evidence (mandato'),
    ('5-strict.md', 'ae4d1136c42d774453ec1b427861c99a29918c1380f9faa2a72c9e53e840c560', '**Provider-neutral model routing (mandat'),
    ('5-strict.md', '4c83cd86ddfbc19e50cb91e3d420267b089e422849e0d356526bd06dbe9b2c06', '**Bounded safe host controller (availabl'),
    ('5-strict.md', '42f8aa9c7cf212593b3cb8626ee4e3ec330288feb567773a3b3122f8847026da', '**Isolated checkout lifecycle (opt-in, e'),
]


def read(*parts):
    with open(os.path.join(SKILL, *parts), "rb") as f:
        return f.read().replace(b"\r\n", b"\n")


def line_hashes(*parts):
    return {hashlib.sha256(x.encode()).hexdigest() for x in read(*parts).decode("utf-8").split("\n")}


class TextSplit(unittest.TestCase):
    def test_every_moved_line_is_verbatim_in_its_new_file(self):
        found = {n: line_hashes("phases", n) for n in EXTRACTED}
        for name, digest, start in MOVED_LINES:
            self.assertIn(digest, found[name], "%s: строка «%s…» потеряна или изменена" % (name, start))

    def test_moved_lines_are_gone_from_the_normal_path(self):
        found = {n: line_hashes("phases", n) for n in set(EXTRACTED.values())}
        for name, digest, start in MOVED_LINES:
            self.assertNotIn(digest, found[EXTRACTED[name]], "%s осталась в %s" % (start, EXTRACTED[name]))

    def test_each_extracted_file_is_named_by_its_phase_and_the_skill_table(self):
        table = read("SKILL.md").decode("utf-8")
        for name, owner in EXTRACTED.items():
            self.assertIn(name, read("phases", owner).decode("utf-8"), owner)
            self.assertIn("phases/" + name, table, "SKILL.md")

    def test_normal_path_stays_under_its_size_limit(self):
        total = sum(len(read(*n.split("/"))) for n in NORMAL_PATH)
        self.assertLessEqual(total, NORMAL_PATH_LIMIT, "обычный путь %d байт, порог %d" % (total, NORMAL_PATH_LIMIT))


class DashboardAnswers(unittest.TestCase):
    """R33: фазы знают `ap.py await` и вид ожидания `accept` (docs/adr/0015)."""

    def test_phases_and_agents_md_name_await(self):
        self.assertIn("`await [--timeout 300]`", read("phases", "0-instruments.md").decode("utf-8"))
        for name in ("2-briefing", "3-spec", "4-plan", "8-final"):
            self.assertIn("ap.py await", read("phases", name + ".md").decode("utf-8"), name)
        with open(os.path.join(ROOT, "AGENTS.md"), encoding="utf-8") as f:
            self.assertIn("ap.py await", f.read())

    def test_ask_kinds_in_instruments_list_accept_and_final_asks_it_in_manual_only(self):
        self.assertIn(r"ask briefing\|spec\|plan\|accept\|action\|stop", read("phases", "0-instruments.md").decode("utf-8"))
        final = read("phases", "8-final.md").decode("utf-8")
        self.assertIn("ap.py ask accept", final)
        self.assertIn("manual only", final)


class Digests(unittest.TestCase):
    """Выжимки тяжёлых фаз (ADR 0034): короче полного текста, называют его, не выдумывают команд."""
    NAMES = ("0-modes", "0-preflight", "1-manifest", "3-spec", "4-plan", "5-subagents", "5-host-claude", "6-review", "8-final")

    def test_each_digest_is_short_and_points_at_the_full_text(self):
        for n in self.NAMES:
            d, full = read("phases", "short", n + ".md"), read("phases", n + ".md")
            self.assertLess(len(d), len(full) * 0.6, n)
            self.assertIn(("phases/%s.md" % n).encode(), d, n)
            self.assertIn(b"Read the full text only if", d, n)

    def test_digest_commands_exist_in_the_full_phase_or_skill(self):
        import re
        pool = b"".join(read("phases", f) for f in os.listdir(os.path.join(SKILL, "phases")) if f.endswith(".md")) + read("SKILL.md")
        for n in self.NAMES:
            for cmd in set(re.findall(rb"ap\.py ([a-z][a-z-]+)", read("phases", "short", n + ".md"))):
                self.assertIn(b"ap.py " + cmd, pool, "%s: команды %s нет в фазах" % (n, cmd.decode()))

    def test_unconfirmed_by_the_blind_checker_is_the_same_rule_in_both_texts(self):
        """G4: ответ «не подтверждено» — расхождение, свой прогон оркестратора его не заменяет."""
        start = "**Not confirmed by the checker = not `matched`.**"
        end = "what blocked the launch."
        full, digest = (read(*p).decode("utf-8") for p in (("phases", "8-final.md"), ("phases", "short", "8-final.md")))
        for text in (full, digest):
            self.assertEqual(text.count(start), 1)
        rule = full[full.index(start):full.index(end) + len(end)]
        self.assertIn(rule, digest)
        for part in ("`--mismatch`", "whatever your own run or test shows", "fresh checker", "«Что нужно от тебя»"):
            self.assertIn(part, rule)
        self.assertEqual(full.count("«не подтверждено» и что помешало"), 2, "ответ предлагают оба промпта приёмщика")

    def test_skill_md_makes_digests_the_default(self):
        s = read("SKILL.md").decode("utf-8")
        self.assertIn("phases/short/", s)
        self.assertIn("full file wins", s)

    MARKERS = {"0-modes": ["ap.py ask action", "audit"], "1-manifest": ["[REDACTED", "dropped", "--by-user", "sk_test_", "github_pat_", "ya29.", "доступ"],
               "3-spec": ["Fable"], "6-review": ["Fable", "You never widen"], "8-final": ["BLIND_ROUNDS", "G4", "--by-user", "Fable"],
               "5-subagents": ["Fable", "5-host-codex.md", "Luna", "5-repair.md"], "4-plan": ["Fable", "handoff", "Sonnet"]}

    def test_prohibition_markers_survive_in_digests(self):
        for n, marks in self.MARKERS.items():
            d = read("phases", "short", n + ".md").decode("utf-8")
            for m in marks:
                self.assertIn(m, d, "%s: в выжимке пропал «%s»" % (n, m))

    def test_skill_md_does_not_send_strict_stages_to_digests(self):
        s = read("SKILL.md").decode("utf-8")
        line = next(x for x in s.splitlines() if x.startswith("**Digests first"))
        for n in ("5-strict", "4-plan-strict", "4-plan-opus", "5-sequential-host", "audit"):
            self.assertNotIn(n, line)
            self.assertFalse(os.path.exists(os.path.join(SKILL, "phases", "short", n + ".md")), n)


if __name__ == "__main__":
    unittest.main()
