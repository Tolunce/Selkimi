"""Pure tests for per-model reasoning depth settings and automatic choices."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import engines  # noqa: E402
import models  # noqa: E402
import reasoning  # noqa: E402


def task(text="", complexity="medium", **extra):
    data = {"messages": [{"who": "我", "text": text}], "assessment": {"complexity": complexity} if complexity else None}
    data.update(extra)
    return data


class ReasoningTests(unittest.TestCase):
    def test_supported_settings(self):
        self.assertEqual(set(reasoning.DS_EFFORTS), {"off", "low", "high", "max"})
        self.assertEqual(set(reasoning.GPT_EFFORTS), {"low", "medium", "high", "xhigh", "max", "ultra", "persistent"})
        self.assertEqual(reasoning.resolve(task(dsEffort="off"), "DS", "chat"), "off")
        self.assertEqual(reasoning.resolve(task(gptEffort="ultra"), "GPT", "review"), "ultra")
        self.assertEqual(reasoning.resolve(task(dsEffort="nonsense"), "DS", "chat"), reasoning.resolve(task(), "DS", "chat"))

    def test_auto_uses_task_complexity_and_role(self):
        simple = task("帮我翻译这句话", None)
        self.assertEqual(reasoning.task_complexity(simple), "simple")
        self.assertEqual(reasoning.resolve(simple, "DS", "assess"), "low")
        self.assertEqual(reasoning.resolve(simple, "DS", "patch"), "low")
        self.assertEqual(reasoning.resolve(simple, "DS", "locate"), "low")
        self.assertEqual(reasoning.resolve(simple, "DS", "review"), "high")
        self.assertEqual(reasoning.resolve(simple, "GPT", "chat"), "medium")
        self.assertEqual(reasoning.resolve(simple, "GPT", "planning"), "medium")
        self.assertEqual(reasoning.resolve(simple, "GPT", "review"), "high")

        medium = task("优化这个项目", "medium", goalRun={"round": 5})
        self.assertEqual(reasoning.task_complexity(medium), "medium")
        self.assertEqual(reasoning.resolve(medium, "DS", "patch"), "high")
        self.assertEqual(reasoning.resolve(medium, "DS", "locate"), "low")
        self.assertEqual(reasoning.resolve(medium, "DS", "chat"), "high")
        self.assertEqual(reasoning.resolve(medium, "DS", "review"), "max")
        self.assertEqual(reasoning.resolve(medium, "DS", "team"), "low")
        self.assertEqual(reasoning.resolve(medium, "GPT", "chat"), "high")
        self.assertEqual(reasoning.resolve(medium, "GPT", "planning"), "high")
        self.assertEqual(reasoning.resolve(medium, "GPT", "review"), "high")

        hard = task("请做架构重构、并发安全审计、多文件兼容性回归测试和性能优化，并给出严格证明", "medium")
        self.assertEqual(reasoning.task_complexity(hard), "complex")
        self.assertEqual(reasoning.resolve(hard, "DS", "patch"), "max")
        self.assertEqual(reasoning.resolve(hard, "DS", "locate"), "high")
        self.assertEqual(reasoning.resolve(hard, "GPT", "planning"), "xhigh")
        self.assertEqual(reasoning.resolve(hard, "GPT", "review"), "xhigh")
        self.assertEqual(reasoning.resolve(hard, "GPT", "chat"), "max")

    def test_retry_and_takeover_raise_depth_only_for_auto(self):
        retry = task("优化这个项目", "medium", goalRun={"round": 5}, retryMax=True, recovery="上一次超时")
        self.assertEqual(reasoning.resolve(retry, "DS", "patch"), "max")
        self.assertEqual(reasoning.resolve(retry, "GPT", "planning"), "xhigh")
        self.assertEqual(reasoning.resolve(retry, "GPT", "review"), "xhigh")
        takeover = task("优化这个项目", "medium", goalRun={"round": 5}, takeover="GPT 额度已用尽")
        self.assertEqual(reasoning.resolve(takeover, "DS", "team"), "max")
        self.assertEqual(reasoning.resolve(takeover, "DS", "assess"), "low")
        custom = task("优化这个项目", "medium", dsEffort="low", recovery="上一次超时", retryMax=True)
        self.assertEqual(reasoning.resolve(custom, "DS", "patch"), "low")

    def test_explicit_request_in_latest_user_message(self):
        self.assertEqual(reasoning.requested_effort("请用最高思考深度完成这件事", "DS"), "max")
        self.assertEqual(reasoning.requested_effort("请用最高思考深度完成这件事", "GPT"), "max")
        self.assertEqual(reasoning.requested_effort("请用 DS 高思考，GPT 低思考", "DS"), "high")
        self.assertEqual(reasoning.requested_effort("请用 DS 高思考，GPT 低思考", "GPT"), "low")
        self.assertEqual(reasoning.requested_effort("不要思考，直接回答", "DS"), "off")
        self.assertEqual(reasoning.requested_effort("不要思考，直接回答", "GPT"), "low")
        self.assertIsNone(reasoning.requested_effort("深度分析这个问题的原因", "GPT"))
        # User wording wins over auto, explicit saved settings win over wording.
        said = task("请用最高思考，优化这个项目", "medium")
        self.assertEqual(reasoning.resolve(said, "DS", "locate"), "max")
        self.assertEqual(reasoning.resolve(said, "GPT", "planning"), "max")
        saved = task("请用最高思考，优化这个项目", "medium", gptEffort="medium", dsEffort="low")
        self.assertEqual(reasoning.resolve(saved, "DS", "patch"), "low")
        self.assertEqual(reasoning.resolve(saved, "GPT", "review"), "medium")

    def test_nearest_supported_gpt_effort(self):
        supported = ["low", "medium", "high", "xhigh"]
        self.assertEqual(reasoning.clamp_gpt("max", supported), "xhigh")
        self.assertEqual(reasoning.clamp_gpt("ultra", supported), "xhigh")
        self.assertEqual(reasoning.clamp_gpt("low", supported), "low")
        self.assertEqual(reasoning.resolve(task(gptEffort="max"), "GPT", "review", supported=supported), "xhigh")
        self.assertEqual(reasoning.resolve(task("请用 ultra", "complex"), "GPT", "chat", supported=supported), "xhigh")

    def test_models_validate_and_effort_catalog(self):
        old_gpts = dict(models.gpts)
        old_efforts = dict(models.gpt_efforts)
        try:
            models.gpts["fake-gpt"] = "Fake GPT"
            models.gpt_efforts["fake-gpt"] = ["low", "medium", "high", "xhigh"]
            models.validate("team", "fake-gpt", "deepseek-flash", "", "high", "auto")
            models.validate("team", "", "deepseek-flash", "", "auto", "off")
            with self.assertRaises(ValueError):
                models.validate("team", "fake-gpt", "deepseek-flash", "", "ultra", "auto")
            with self.assertRaises(ValueError):
                models.validate("team", "fake-gpt", "deepseek-flash", "", "auto", "medium")
            self.assertEqual(models.gpt_efforts_for("fake-gpt"), ["low", "medium", "high", "xhigh"])
        finally:
            models.gpts.clear()
            models.gpts.update(old_gpts)
            models.gpt_efforts.clear()
            models.gpt_efforts.update(old_efforts)

    def test_all_ds_config_patches_match_effort(self):
        self.assertEqual(set(engines.DS_SPECS), set(reasoning.DS_EFFORTS))
        for effort, (name, timeout) in engines.DS_SPECS.items():
            self.assertTrue((engines.HERE / "provider-defaults" / name).is_file())
            self.assertGreater(timeout, 0)
        # Run in a clean child with the real LOCALAPPDATA; other tests isolate the
        # app data directory in-process but do not change where DSH is installed.
        real_local = str(Path(os.environ.get("USERPROFILE", str(Path.home()))) / "AppData" / "Local")
        code = (
            "import sys,tempfile;sys.path.insert(0," + repr(str(ROOT)) + ");import engines\n"
            "for effort,(name,timeout) in engines.DS_SPECS.items():\n"
            " with tempfile.TemporaryDirectory() as d: engines.flash.check(d,engines.HERE/'provider-defaults'/name,'deepseek-flash')\n"
            "print('OK')\n"
        )
        env = dict(os.environ, LOCALAPPDATA=real_local)
        proc = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, encoding="utf-8", timeout=90)
        self.assertEqual(proc.returncode, 0, proc.stderr[-800:])


if __name__ == "__main__":
    unittest.main(verbosity=2)
