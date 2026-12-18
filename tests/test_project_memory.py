"""End-to-end regression tests for the installed-format project-memory Skill."""

import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import unittest

PM = Path(__file__).resolve().parents[1] / "skills/project-memory/scripts/memory.py"


class Memory(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "中文 project"
        self.root.mkdir()
        self.docs = self.root / "docs"

    def call(self, *args, **kwargs):
        return self.call_at(self.root, *args, **kwargs)

    def call_at(self, root, cmd, *args, fail=False):
        res = subprocess.run(
            [sys.executable, "-I", "-B", str(PM), cmd, str(root), *args],
            capture_output=True,
            encoding="utf-8",
            env=dict(os.environ, HOME=str(self.root.parent), USERPROFILE=str(self.root.parent)),
            cwd=root,
        )
        self.assertEqual(res.returncode, int(fail), (res.stdout, res.stderr))
        self.assertNotIn("Traceback", res.stderr)
        return res.stdout

    def snapshot(self, root=None):
        root = root or self.root
        return {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}

    def test_modes_preserve_manual_content(self):
        for mode in ("minimal", "light", "standard"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as temp:
                root = Path(temp) / mode
                root.mkdir()
                opts = ("--index", "guide/home.md", "--entry", "team/rules.md")
                args = (*opts, "--mode", mode)
                self.call_at(root, "init", *args)
                self.assertEqual(list(root.iterdir()), [])
                self.call_at(root, "init", *args, "--apply")
                self.call_at(root, "audit", *opts, "--strict")
                with (root / "guide/home.md").open("a", encoding="utf-8") as f:
                    f.write("\n保留这段说明。\n")
                before = self.snapshot(root)
                self.call_at(root, "init", *args, "--apply")
                self.assertEqual(before, self.snapshot(root))

    def test_adopt(self):
        p = self.root / "AGENTS.md"
        original = b"# Local policy\n"
        p.write_bytes(original)
        opts = ("--entry", "AGENTS.md", "--mode", "standard", "--apply")
        self.call("init", *opts)
        self.assertEqual(p.read_bytes(), original)
        self.call("init", *opts, "--extend")
        self.assertTrue(p.read_bytes().startswith(original))
        self.assertIn("docs/README.md", p.read_text())
        before = self.snapshot()
        self.call("init", *opts, "--extend")
        self.assertEqual(before, self.snapshot())

    def test_neutral_minimal(self):
        self.call("init", "--apply")
        self.assertEqual(set(self.snapshot()), {Path("docs/README.md")})
        before = self.snapshot()
        self.call("audit", "--strict")
        self.call("init", "--apply")
        self.assertEqual(before, self.snapshot())

    def test_no_implicit_entry_in_any_mode(self):
        for mode in ("minimal", "light", "standard"):
            with self.subTest(mode=mode):
                root = self.root / mode
                root.mkdir()
                entry = root / "CLAUDE.md"
                entry.write_bytes(b"# Keep local instructions\n")
                self.call_at(
                    root,
                    "init",
                    "--index",
                    "handbook/start.md",
                    "--mode",
                    mode,
                    "--extend",
                    "--apply",
                )
                self.assertEqual(set(root.iterdir()), {root / "handbook", entry})
                self.assertEqual(entry.read_bytes(), b"# Keep local instructions\n")
                self.assertTrue((root / "handbook/start.md").is_file())

    def test_only_requested_entries_in_existing_project(self):
        guide = self.root / "handbook/start.md"
        guide.parent.mkdir()
        guide.write_bytes(b"# Manual navigation\n")
        entries = ("QWEN.md", "team/CLAUDE.md")
        opts = ("--index", "handbook/start.md", "--entry", entries[0], "--entry", entries[1])
        self.call("init", *opts, "--apply")
        self.assertEqual(set(self.snapshot()), {Path("handbook/start.md"), *map(Path, entries)})
        self.assertEqual(guide.read_bytes(), b"# Manual navigation\n")
        self.assertIn("(handbook/start.md)", (self.root / entries[0]).read_text())
        self.assertIn("(../handbook/start.md)", (self.root / entries[1]).read_text())
        self.call("audit", *opts, "--strict")

    def test_shared_knowledge(self):
        existing = self.root / "QWEN.md"
        existing.write_text("# 已有规则\n")
        options = [
            "--index",
            "团队 资料/handbook/开始.md",
            "--entry",
            "QWEN.md",
            "--entry",
            "CLAUDE.md",
            "--entry",
            ".assistant/instructions.md",
            "--entry",
            "AGENTS.md",
        ]
        self.call("init", *options, "--apply")
        self.assertEqual(existing.read_text(), "# 已有规则\n")
        self.call("init", *options, "--extend", "--apply")
        self.assertTrue(existing.read_text().startswith("# 已有规则\n"))
        self.assertEqual(set(self.snapshot()), {Path(name) for name in options[1::2]})
        self.assertFalse(self.docs.exists())
        self.assertIn(
            "../团队%20资料/handbook/开始.md",
            (self.root / ".assistant/instructions.md").read_text(),
        )
        before = self.snapshot()
        self.call("init", *options, "--extend", "--apply")
        self.call("audit", *options, "--strict")
        self.assertEqual(before, self.snapshot())
        existing.write_text("# 保留的规则\n")
        before = self.snapshot()
        self.assertIn("直接链接", self.call("audit", *options, "--strict", fail=True))
        self.assertEqual(before, self.snapshot())

    def test_custom_template_paths(self):
        options = ["--index", "team/knowledge/start.md", "--entry", "team/local.md"]
        self.call("init", *options, "--mode", "standard", "--apply")
        self.call("new", "LL", "导出", *options, "--apply")
        self.assertIn("LL-001", self.call("search", "导出", *options))
        (self.root / "api.py").write_text("def export(): pass\n")
        self.call("generate", "api.py", *options, "--apply")
        (self.root / "notes.md").write_text("[src](api.py)")
        self.call("move", "notes.md", "team/knowledge/reference/迁移.md", *options, "--apply")
        self.call("sync", *options, "--apply")
        self.call("audit", *options)
        self.assertFalse(self.docs.exists())
        self.assertIn(
            "team/knowledge/start.md",
            plistlib.loads(self.call("schedule", *options).encode())["ProgramArguments"],
        )

    def test_existing_native_knowledge(self):
        (self.root / "guide").mkdir()
        (self.root / "guide/main.md").write_text("# Guide\n")
        (self.root / "plan.md").write_text("[Guide](guide/main.md)")
        (self.root / "settings.json").write_text('{"instructions": "guide/main.md"}')
        before = self.snapshot()
        self.call("audit", "--index", "guide/main.md", "--strict")
        self.call("init", "--index", "guide/main.md", "--apply")
        self.call("init", "--entry", "settings.json", "--extend", "--apply", fail=True)
        self.call("init", "--entry", "../other.md", "--apply", fail=True)
        self.assertEqual(before, self.snapshot())

    def test_legacy_opt_in(self):
        p = self.docs / "plans/PLAN-001-old.md"
        p.parent.mkdir(parents=True)
        p.write_text("# Development plans")
        self.call("audit", "--strict")
        self.assertIn("索引", self.call("audit", "--legacy", fail=True))

    def test_light(self):
        self.call("init", "--mode", "light", "--apply")
        self.assertFalse((self.docs / "plans").exists())
        for t in ("导出列表", "归档"):
            self.call("new", "TASK", t, "--apply")
        self.assertIn("TASK-002", (self.docs / "STATUS.md").read_text())
        self.assertEqual(json.loads(self.call("audit", "--json"))["records"], {"TASK": 2})

    def test_handoff(self):
        self.call("init", "--mode", "light", "--apply")
        self.call("new", "TASK", "检查交接", "--apply")
        record = self.docs / "records/TASK-001-检查交接.md"
        body = record.read_text(encoding="utf-8")
        for field, value in (("关键词", "交接"), ("下一步", "复查入口链接"), ("依据", "临时项目")):
            body = body.replace(f"- {field}：\n", f"- {field}：{value}\n")
        record.write_text(body, encoding="utf-8")
        self.call("sync", "--apply")
        status = self.docs / "STATUS.md"
        self.assertIn("复查入口链接", status.read_text(encoding="utf-8"))
        self.call("audit", "--strict")
        record.write_text(body.replace("状态：进行中", "状态：已完成"), encoding="utf-8")
        self.call("sync", "--apply")
        self.assertNotIn("TASK-001", status.read_text(encoding="utf-8"))
        self.assertIn("TASK-001", (self.docs / "records/README.md").read_text(encoding="utf-8"))
        self.call("audit", "--strict")

    def test_local_success_does_not_close_acceptance(self):
        self.call("init", "--mode", "standard", "--apply")
        self.call("new", "PLAN", "保留旧请求", "--apply")
        plan = next(self.docs.glob("plans/PLAN-*.md"))
        body = (
            plan.read_text()
            .replace("草案", "已完成")
            .replace("依据：", "依据：仅本地回放")
            .replace("关键词：", "关键词：兼容")
            .replace("实现：待处理", "实现：已完成 示例实现")
            .replace("本地测试：待处理", "本地测试：通过 本机用例")
        )
        plan.write_text(body + "\n- [R1] 保留旧请求\n| R1 | 默认值 | 回放 | 通过 本机用例 |\n")
        self.call("sync", "--apply")
        before = self.snapshot()
        result = self.call("audit", fail=True)
        for pending in ("联调", "部署", "验收"):
            self.assertIn(pending + " 未关闭", result)
        self.assertEqual(before, self.snapshot())

    def test_plan(self):
        self.call("init", "--mode", "standard", "--apply")
        self.call("new", "PLAN", "兼容模式", "--apply")
        p = next(self.docs.glob("plans/PLAN-*.md"))
        self.assertIn("PLAN-001", p.name)
        s = p.read_text().replace("草案", "已完成") + "\n- [R1] 保留行为\n"
        p.write_text(s)
        self.assertIn("未覆盖需求", self.call("audit", fail=True))
        p.write_text(
            s.replace("待处理", "通过 本地报告 L1")
            .replace("依据：", "依据：本地报告")
            .replace("关键词：", "关键词：兼容")
            + "\n| R1 | 模块 | 回放 | 通过 本地报告 |\n"
        )
        self.call("sync", "--apply")
        self.call("audit", "--strict")
        self.assertNotIn("PLAN-001", (self.docs / "STATUS.md").read_text())
        (p.parent / "PLAN-001-重复.md").write_text(p.read_text())
        self.assertIn("冲突", self.call("audit", fail=True))

    def test_records(self):
        self.call("init", "--mode", "standard", "--apply")
        self.call("new", "LL", "缓存失效", "--apply")
        self.call("new", "ADR", "存储策略", "--apply")
        self.assertIn("LL-001", self.call("search", "缓存"))
        self.assertIn("ADR-001", self.call("search", "存储"))
        self.assertIn("存储", self.call("inventory"))
        q = next(self.docs.glob("decisions/ADR-*.md"))
        q.write_text(q.read_text().replace("提议", "已被替代"))
        self.assertIn("缺少替代记录", self.call("audit", fail=True))

    def test_move(self):
        self.call("init", "--mode", "standard", "--apply")
        p = self.root / "notes"
        p.mkdir()
        src = p / "old doc.md"
        src.write_text("# 旧文档\n[a](../README.md)\n")
        link = self.root / "README.md"
        link.write_text("[旧](notes/old%20doc.md#id)\n```\n[x](notes/old%20doc.md)\n```\n")
        args = ["notes/old doc.md", "docs/reference/新.md"]
        before = self.snapshot()
        self.call("move", *args)
        self.assertEqual(before, self.snapshot())
        self.call("move", *args, "--apply")
        self.assertFalse(src.exists())
        self.assertIn("新.md#id", link.read_text())
        self.assertIn("[x](notes/old%20doc.md)", link.read_text())
        self.assertIn("../../README.md", (self.root / args[1]).read_text())
        self.call("sync", "--apply")
        self.call("audit")
        src.write_text("保留")
        self.call("move", *args, "--apply", fail=True)
        self.assertEqual(src.read_text(), "保留")

    def test_stale_generated(self):
        self.call("init", "--mode", "standard", "--apply")
        p = self.root / "api.py"
        p.write_text("raise RuntimeError()\nclass A:\n    def method(self): pass\n")
        self.call("generate", "api.py", "--apply")
        self.assertIn("A.method", (self.docs / "generated/python-api.md").read_text())
        self.call("audit", "--strict")
        p.write_text("def another(): pass\n")
        self.assertIn("重新生成", self.call("audit", fail=True))

    def test_paths(self):
        outside = self.root.parent / "other"
        outside.mkdir()
        (self.root / "docs").symlink_to(outside)
        self.call("init", "--apply", fail=True)
        self.assertFalse(list(outside.iterdir()))
        self.call("move", "../out.md", "docs/sub/name.md", "--apply", fail=True)

    def test_periodic(self):
        self.call("init", "--mode", "standard", "--apply")
        job = plistlib.loads(self.call("schedule").encode())
        self.assertEqual(job["StartCalendarInterval"]["Weekday"], 1)
        self.call("audit", "--weekly")
        report = next((self.root.parent / "Library/Logs" / job["Label"]).glob("*.json"))
        self.assertEqual(json.loads(report.read_text())["errors"], 0)

    def test_broken(self):
        self.call("init", "--mode", "standard", "--apply")
        p = self.docs / "reference/约束.md"
        p.write_text("- 最后核对日期：2020-01-01\n[missing](missing.md)")
        out = self.call("audit", fail=True)
        for key in ("缺失", "核对日期距今", "托管内容已过期"):
            self.assertIn(key, out)

    def test_missing_metadata_and_compare(self):
        self.call("init", "--mode", "standard", "--apply")
        base = self.root / "previous.json"
        base.write_text(self.call("audit", "--json"))
        self.call("new", "PLAN", "检索", "--apply")
        p = next(self.docs.glob("plans/PLAN*.md"))
        p.write_text(p.read_text().replace("- 编号：PLAN-001", "").replace("- 依据：", ""))
        out = json.loads(self.call("audit", "--json", "--compare", str(base), fail=True))
        messages = str(out["changes"]["新增"])
        self.assertIn("缺少编号", messages)
        self.assertIn("缺少依据", messages)

    def test_legacy_index_and_cross_reference(self):
        self.call("init", "--mode", "standard", "--apply")
        idx = self.docs / "plans/README.md"
        idx.write_text("# 原索引\n下一条 PLAN-002\n| PLAN-001 | 已取消 |\n")
        self.call("new", "PLAN", "编码", "--apply")
        p = next(self.docs.glob("plans/PLAN-002-*.md"))
        idx.write_text(idx.read_text() + f"| PLAN-002 | [编码]({p.name}) | 草案 |\n")
        (self.docs / "testing/PLAN-002-报告.md").write_text("# 关联测试")
        self.call("sync", "--apply")
        self.call("audit")


if __name__ == "__main__":
    unittest.main()
