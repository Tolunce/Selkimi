"""Reliability tests for library skills: redaction, complete paging and workflows."""
import os
import sys
import tempfile
import threading
import unittest
import hashlib
import zipfile
from pathlib import Path

_TMP = tempfile.TemporaryDirectory(prefix="Selkimi-skills-test-")
os.environ["LOCALAPPDATA"] = _TMP.name
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import flash  # noqa: E402
import jobs  # noqa: E402
import resources  # noqa: E402
import toolbox  # noqa: E402
import workflows  # noqa: E402


class SkillReliabilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        resources.scan()

    def find_skill(self, name, query=None):
        hits = resources.search_skills(query or name, 30)
        return next((h for h in hits if h["name"].lower() == name.lower()), None)

    def blocked_skill(self):
        # A real catalog skill whose instructions matched the secret pattern
        # only because of documentation placeholders (API_KEY=..., etc.).
        for h in resources.search_skills("pdf", 30):
            try:
                if flash.SENSITIVE.search(resources.content(h["id"])):
                    return h
            except Exception:
                pass
        for sid, s in resources.skills.items():
            try:
                if flash.SENSITIVE.search(resources.content(sid)):
                    return dict(id=sid, name=s.get("name", ""), source=s.get("source", ""))
            except Exception:
                pass
        self.skipTest("catalog has no placeholder-sensitive skill to test")

    def test_placeholder_sensitive_skills_are_redacted_not_dropped(self):
        h = self.blocked_skill()
        self.assertEqual(resources.safe_skills([h]), [h])
        excerpt = resources.skill_excerpt(h["id"], "pdf", 3500)
        self.assertTrue(excerpt.strip())
        self.assertIsNone(flash.SENSITIVE.search(excerpt))
        rules = jobs._skill_rules({"skills": [h["id"]]}, "使用 pdf 技能")
        self.assertIn("PDF Processing Guide", rules)
        self.assertIn("skill_load", rules)
        self.assertIn("示例值已省略", rules)
        self.assertIsNone(flash.SENSITIVE.search(rules))
        loaded = toolbox._skill_load({"id": h["id"]}, None)
        self.assertTrue(loaded["ok"])
        self.assertIsNone(flash.SENSITIVE.search(loaded["output"]))
        # This is the exact transport path that used to raise "疑似敏感信息，未发送".
        prepared = flash.prepare("前置系统说明\n" + loaded["output"], None, workbench=True)
        self.assertIn("技能 id", prepared)

    def test_long_skill_pages_reach_the_end_and_each_page_fits_transport(self):
        h = self.find_skill("long-horizon-prompting")
        if not h:
            self.skipTest("long-horizon-prompting sample skill is not installed")
        raw = resources.content(h["id"])
        self.assertGreater(len(raw), toolbox.SKILL_LOAD_CHARS)
        first = toolbox._skill_load({"id": h["id"]}, None)
        self.assertTrue(first["ok"], first)
        self.assertEqual(first["total_chars"], len(raw))
        self.assertEqual(first["offset"], 0)
        self.assertIsNotNone(first["next_offset"])
        self.assertGreater(first["next_offset"], 0)
        forwarded = toolbox._format_result_for_model(first)
        self.assertLessEqual(len(forwarded), 18000)
        self.assertIn("分页", forwarded)
        self.assertIn("offset=" + str(first["next_offset"]), forwarded)
        self.assertIsNone(flash.SENSITIVE.search(first["output"]))

        offset, pages, last = 0, 0, None
        while True:
            page = toolbox._skill_load({"id": h["id"], "offset": offset}, None)
            self.assertTrue(page["ok"], page)
            self.assertEqual(page["offset"], offset)
            self.assertIsNone(flash.SENSITIVE.search(page["output"]))
            self.assertLessEqual(len(toolbox._format_result_for_model(page)), 18000)
            pages += 1
            last = page
            if page["next_offset"] is None:
                break
            self.assertGreater(page["next_offset"], offset)
            offset = page["next_offset"]
            self.assertLess(pages, 12)
        self.assertGreaterEqual(pages, 2)
        self.assertEqual(last["total_chars"], len(raw))
        self.assertIsNone(last["next_offset"])
        tail = resources.model_safe_skill_text(raw[-300:]).strip()
        if tail:
            self.assertIn(tail, last["output"])
        self.assertIn("技能末尾", last["output"])

    def test_duplicate_skill_name_requires_id_instead_of_loading_wrong_one(self):
        matches = [sid for sid, s in resources.skills.items()
                   if str(s.get("name", "")).strip().lower() == "literature-review"]
        if len(matches) < 2:
            self.skipTest("no duplicate-named sample skill in this catalog")
        with self.assertRaises(ValueError) as cm:
            toolbox._skill_load({"name": "literature-review"}, None)
        message = str(cm.exception)
        self.assertIn("id=", message)
        self.assertIn(matches[0], message)
        loaded = toolbox._skill_load({"id": matches[0]}, None)
        self.assertTrue(loaded["ok"])
        self.assertEqual(loaded["skill_id"], matches[0])

    def test_excerpt_starts_at_body_not_frontmatter_and_mentions_full_load(self):
        h = self.find_skill("long-horizon-prompting")
        if not h:
            self.skipTest("long-horizon-prompting sample skill is not installed")
        excerpt = resources.skill_excerpt(h["id"], "", 3500)
        self.assertIn("# Long-Horizon Prompting", excerpt)
        self.assertNotIn("name: long-horizon-prompting", excerpt)
        self.assertIn("skill_load(id=", excerpt)
        self.assertIn("offset=0", excerpt)

    def test_submit_workflow_keeps_selected_skills(self):
        h = self.find_skill("pdf")
        if not h:
            self.skipTest("pdf skill is not installed")
        wf = workflows.normalize(workflows.builtin_pair())
        tid = "skills-wf-submit-test"
        task = {"id": tid, "messages": [], "project": "", "skills": [], "time": 1,
                "steps": [], "status": "待开始", "mode": "auto", "workflowRun": {}}
        old_put, old_save, old_get = jobs.q.put, jobs.save, workflows.get
        try:
            jobs.q.put = lambda item: None
            jobs.save = lambda task: None
            workflows.get = lambda wid: wf
            jobs.submit_workflow(task, {"workflowId": wf["id"], "skills": [h["id"]]}, "按选中的技能执行")
        finally:
            jobs.q.put, jobs.save, workflows.get = old_put, old_save, old_get
            jobs.active.pop(tid, None)
        self.assertEqual(task["skills"], [h["id"]])
        self.assertEqual(task["route"], "workflow")
        self.assertEqual(task["workflowRun"]["status"], "queued")

    def test_workflow_nodes_receive_the_selected_skill_even_if_auto_misses(self):
        h = self.find_skill("pdf")
        if not h:
            self.skipTest("pdf skill is not installed")
        wf = workflows.normalize(workflows.builtin_pair())
        wf["id"] = "skills-wf-body-test"
        task = {"id": "skills-wf-body-test", "status": "进行中", "project": "",
                "messages": [{"who": "我", "text": "请按我选的库内技能写一份操作说明", "at": 1}],
                "skills": [h["id"]], "steps": [], "events": [],
                "workflowRun": {"id": wf["id"], "name": wf["name"], "tier": wf["tier"], "definition": wf}}
        prompts = []
        old_save, old_gpt, old_ds = jobs.save, jobs.E.gpt, jobs.E.ds

        def fake_gpt(prompt, stream, cancel, selected="", **kwargs):
            prompts.append(("GPT", prompt))
            if "拆解" in prompt:
                return "1. 依据技能写出 PDF 处理说明。", {"model": "stub-gpt", "totalTokens": 2, "effort": kwargs.get("effort")}
            return "最终答复。", {"model": "stub-gpt", "totalTokens": 2}

        def fake_ds(prompt, stream, cancel, effort="low", selected="deepseek-flash"):
            prompts.append(("DS", prompt))
            return "执行完成。", {"model": "stub-ds", "totalTokens": 2}

        try:
            jobs.save = lambda t: None
            jobs.E.gpt, jobs.E.ds = fake_gpt, fake_ds
            outcome = jobs.run_workflow(task, threading.Event())
        finally:
            jobs.save, jobs.E.gpt, jobs.E.ds = old_save, old_gpt, old_ds
        self.assertEqual(outcome, "已完成")
        self.assertTrue(prompts)
        for who, prompt in prompts:
            self.assertIn("PDF Processing Guide", prompt, who)
            self.assertNotIn("api_key =", prompt.lower())

    def test_zip_import_keeps_bundled_references_and_skips_traversal(self):
        tmp = tempfile.TemporaryDirectory(prefix="Selkimi-skill-zip-")
        archive = Path(tmp.name) / "skill.zip"
        skill_text = "---\nname: zip-support-test\ndescription: test\n---\n# Body\nRead references/guide.md\n"
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr("pack/SKILL.md", skill_text)
            z.writestr("pack/references/guide.md", "supporting detail 42")
            z.writestr("pack/scripts/tool.py", "print('ok')\n")
            z.writestr("pack/../evil.txt", "must not escape")
        old_data = resources.DATA
        resources.DATA = Path(tmp.name) / "data"
        try:
            resources.add_zip(str(archive))
            key = hashlib.sha256(skill_text.encode("utf-8")).hexdigest()[:16]
            root = resources.DATA / "library" / key
            self.assertTrue((root / "SKILL.md").is_file())
            self.assertEqual((root / "references" / "guide.md").read_text(encoding="utf-8"), "supporting detail 42")
            self.assertEqual((root / "scripts" / "tool.py").read_text(encoding="utf-8"), "print('ok')\n")
            self.assertFalse((resources.DATA / "evil.txt").exists())
            self.assertFalse((resources.DATA / "library" / "evil.txt").exists())
        finally:
            resources.DATA = old_data
            resources.scan()
            tmp.cleanup()


if __name__ == "__main__":
    unittest.main(verbosity=2)
