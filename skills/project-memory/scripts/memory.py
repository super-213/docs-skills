#!/usr/bin/env python3
"""Local project memory maintenance. Python 3.9+, no dependencies."""
import argparse
import ast
import collections
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import stat
import sys
import tempfile
from urllib.parse import unquote, urlsplit

HERE = Path(__file__).resolve()
ASSETS = HERE.parent.parent / "assets"
TODAY = dt.date.today()
# The optional Markdown helper has no host detection or implicit host writes.
DEFAULT_INDEX = Path("docs/README.md")
INDEX = DEFAULT_INDEX
DOCS = INDEX.parent
ENTRIES = ()
KINDS = {"PLAN": "plans", "LL": "lessons-learned", "ADR": "decisions", "TASK": "records"}
DIRS = dict(
    plans="实施计划",
    requirements="需求与验收条件",
    standards="生效规范",
    reference="当前技术参考",
    operations="运行与恢复",
    testing="测试与验收",
    **{"lessons-learned": "排障经验"},
    assets="附件",
    decisions="架构决策",
    records="事项记录",
    generated="自动生成的参考",
)
START, END = "<!-- project-memory:start -->", "<!-- project-memory:end -->"
MARK = "<!-- project-memory:v1 -->"
ID = re.compile(r"^(PLAN|LL|ADR|TASK)-(\d{3,})-(.+)\.md$")
SKIP = {
    ".git",
    ".svn",
    ".hg",
    ".venv",
    "venv",
    ".cache",
    "__pycache__",
    "node_modules",
    "build",
    "dist",
    "target",
    ".build",
    "vendor",
    "inbox",
}
LINK = re.compile(
    r"(?P<prefix>\]\(\s*|^[ ]{0,3}\[[^\]]+\]:\s*)(?P<url><[^>\n]+>|(?:[^\s()<>]|\([^()\n]*\))+)",
    re.M,
)
STATES = {"PLAN": "草案", "LL": "排查中", "ADR": "提议", "TASK": "进行中"}
FINISHED = {"已完成", "已取消", "已被替代", "已关闭", "已验证", "已采纳", "已拒绝", "已废弃"}


def require(cond, msg):
    if not cond:
        raise ValueError(msg)


def safe(name, directory=False):
    p = Path(name)
    require(not p.is_absolute() and ".." not in p.parts and p.parts, f"需仓库内相对路径 {name}")
    require(
        not set(p.parts) & SKIP and not any(x.startswith("._") for x in p.parts), f"排除路径 {p}"
    )
    require(not any(x.is_symlink() for x in [p, *p.parents]), f"跳过符号链接 {p}")
    require(not p.exists() or (p.is_dir() if directory else p.is_file()), f"路径类型冲突 {p}")
    return p


def read(p):
    return safe(p).read_bytes().decode("utf-8")


def relative(target, origin):
    return url(Path(os.path.relpath(target, origin.parent)).as_posix())


def reserved(p):
    return (
        p in ENTRIES
        or p == INDEX
        or p.name in ("README.md", "SKILL.md")
        or p.stem.isupper()
        or "skills" in p.parts
        or any(c.startswith(".") for c in p.parts)
    )


def walk(base):
    def fail(error):
        raise error

    for folder, dirs, names in os.walk(base, onerror=fail):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not (Path(folder) / d).is_symlink())
        for n in sorted(names):
            p = Path(folder) / n
            if not n.startswith("._") and not p.is_symlink() and p.is_file():
                yield p


def documents():
    roots = sorted(
        p for p in Path(".").glob("*.md") if not p.is_symlink() and not p.name.startswith("._")
    )
    paths = set(roots)
    paths.update(p for p in ENTRIES if p.exists())
    if DOCS.is_dir() and DOCS != Path("."):
        paths.update(p for p in walk(DOCS) if p.suffix.lower() == ".md")
    elif DOCS == Path("."):
        for d in DIRS:
            if Path(d).is_dir() and not Path(d).is_symlink():
                paths.update(p for p in walk(d) if p.suffix.lower() == ".md")
    return sorted(paths)


def write_file(p, data, fresh):
    safe(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    if fresh:
        with p.open("xb") as f:
            f.write(data)
        return
    with tempfile.NamedTemporaryFile(dir=p.parent, delete=False) as tmp:
        tmp.write(data)
    t = Path(tmp.name)
    try:
        t.chmod(stat.S_IMODE(p.stat().st_mode))
        t.replace(p)
    finally:
        t.unlink(missing_ok=True)


class Batch:
    def __init__(self):
        self.data = {}
        self.old = {}

    def load(self, p):
        p = safe(p)
        if p not in self.old:
            self.old[p] = p.read_bytes() if p.exists() else None
        return self.data.get(p, (self.old[p] or b"").decode("utf-8"))

    def put(self, p, s):
        p = safe(p)
        self.load(p)
        if self.old[p] != s.encode():
            self.data[p] = s

    def create(self, p, s):
        p = safe(p)
        if not p.exists() and p not in self.data:
            self.put(p, s)

    def commit(self, apply, remove=None):
        print(
            "写入" if apply else "预览（加 --apply 执行）", *sorted(map(str, self.data)), sep="\n  "
        )
        if remove:
            print("迁出", remove)
        if not apply:
            return
        done = []
        try:
            for p, s in self.data.items():
                require((p.read_bytes() if p.exists() else None) == self.old[p], f"并发修改 {p}")
                write_file(p, s.encode(), self.old[p] is None)
                done.append(p)
            if remove:
                require(remove.read_bytes() == self.old[remove], "源文件已改变")
                remove.unlink()
        except BaseException:
            for p in reversed(done):
                if p.read_bytes() == self.data[p].encode():
                    if self.old[p] is None:
                        p.unlink()
                    else:
                        write_file(p, self.old[p], False)
            raise


def url(p):
    return (
        str(p)
        .replace("%", "%25")
        .replace(" ", "%20")
        .replace("#", "%23")
        .replace("?", "%3F")
        .replace("(", "%28")
        .replace(")", "%29")
    )


def title(s):
    m = re.search(r"^#\s+(.+)", s, re.M)
    return m[1].strip() if m else ""


def field(s, k):
    m = re.search(
        r"(?:^[-*]?[ \t]*|·[ \t]*)" + re.escape(k) + r"(?:[：:][ \t]*|[ \t]+)([^\n·]*)", s, re.M
    )
    return m[1].strip() if m else ""


def state(s):
    return re.split("[（(，；、。 /]", field(s, "状态"))[0]


def cell(s):
    return re.sub(r"[\[\]|]", " ", s).strip() or "—"


def block(s, body):
    require(
        s.count(START) == s.count(END) == 1 and s.index(START) < s.index(END), "托管区域标记异常"
    )
    return s.split(START)[0] + START + "\n" + body.strip() + "\n" + END + s.split(END)[1]


def managed(heading, note=""):
    return f"# {heading}\n\n{note}\n\n{START}\n{END}\n"


def template(name):
    return (ASSETS / name).read_text(encoding="utf-8")


def sync(b):
    files = sorted(set(documents()) | {p for p in b.data if p.suffix == ".md"})
    entries = collections.defaultdict(list)
    active = []
    for p in files:
        if DOCS not in p.parents or len(p.relative_to(DOCS).parts) < 2 or p.name == "README.md":
            continue
        folder = DOCS / p.relative_to(DOCS).parts[0]
        s = b.load(p)
        label = cell(title(s) or p.stem)
        status = field(s, "状态")
        date = field(s, "更新日期")
        entries[folder].append(
            f"| [{label}]({url(p.relative_to(folder))}) | {cell(status)} | {cell(date)} |"
        )
        record = ID.match(p.name)
        if record and KINDS[record[1]] == folder.name and state(s) not in FINISHED:
            active.append(
                f"- [{label}]({url(p.relative_to(DOCS))}) · {cell(status)} · {cell(field(s,'下一步'))}"
            )
    index = []
    for d, label in DIRS.items():
        folder = DOCS / d
        p = folder / "README.md"
        if p.exists() or p in b.data:
            index.append(f"- [{label}]({d}/README.md)")
            table = "| 文档 | 状态 | 更新日期 |\n| --- | --- | --- |\n" + "\n".join(entries[folder])
            s = b.load(p)
            if START in s:
                b.put(p, block(s, table))
    targets = [(INDEX, index)]
    if INDEX != DOCS / "STATUS.md":
        targets.append((DOCS / "STATUS.md", active or ["暂无未关闭的编号记录。"]))
    for fn, rows in targets:
        s = b.load(fn)
        if START in s:
            b.put(fn, block(s, "\n".join(rows)))


def folder_index(b, d):
    p = DOCS / d / "README.md"
    b.create(p, managed(DIRS[d], f"[返回总览]({relative(INDEX,p)})"))
    return p


def init(a, b):
    if a.mode == "minimal":
        if not INDEX.exists():
            b.create(INDEX, template("navigation.md").replace("@NAME@", a.name))
            # Initialize the new navigation without rewriting other managed files.
            links = [
                f"- [{label}]({d}/README.md)"
                for d, label in DIRS.items()
                if (DOCS / d / "README.md").is_file()
            ]
            b.put(INDEX, block(b.load(INDEX), "\n".join(links)))
    else:
        lite = a.mode == "light"
        dirs = ["records"] if lite else [d for d in DIRS if d not in ("records", "generated")]
        for d in dirs:
            folder_index(b, d)
        home = f"[项目导航]({url(INDEX.name)})"
        b.create(DOCS / "文档管理规范.md", template("rules.md").replace("@HOME@", home))
        b.create(
            DOCS / "STATUS.md",
            managed(
                "当前状态",
                home
                + " · [技术债务](tech-debt.md)\n\n下方汇总未关闭事项。阶段、阻塞与恢复条件可写在此段。",
            ),
        )
        b.create(
            DOCS / "tech-debt.md",
            "# 技术债务\n\n"
            + home
            + "\n\n| 编号 | 影响和依据 | 暂缓原因 | 解决条件 | 关联事项 | 状态 |\n| --- | --- | --- | --- | --- | --- |\n",
        )
        b.create(
            INDEX,
            managed(
                "项目知识导航",
                "[管理规范](文档管理规范.md) · [当前状态](STATUS.md) · [技术债务](tech-debt.md)",
            ),
        )
        sync(b)
        if START not in b.load(INDEX):
            print(f"保留已有 {INDEX}，请沿用项目导航。")
    for path in ENTRIES:
        ref = relative(INDEX, path)
        body = template("entry.md").replace("@INDEX@", ref).rstrip() + "\n"
        s = b.load(path)
        if not path.exists():
            b.put(path, body)
        elif a.extend and ref not in s:
            b.put(path, s + ("\n\n" if s else "") + body)
        elif ref not in s:
            print(f"保留已有入口 {path}，请核对实际导航。")


def new(a, b):
    require(
        re.fullmatch(r"[\w\u4e00-\u9fff.()（）+ -]{1,100}", a.title)
        and a.title.strip() == a.title
        and a.title,
        "题名需为简短文字",
    )
    d = KINDS[a.kind]
    idx = DOCS / d / "README.md"
    top = INDEX
    if a.kind == "TASK" and not Path(idx).exists() and "records/TASK-" in b.load(top):
        idx = top
    if idx != top:
        folder_index(b, d)
    nums = [int(m[2]) for p in documents() if (m := ID.match(p.name)) and m[1] == a.kind]
    nums.extend(
        int(n) for n in re.findall(rf"^\s*(?:\||-|\*)\s*\[?{a.kind}-(\d{{3,}})", b.load(idx), re.M)
    )
    number = f"{a.kind}-{max(nums,default=0)+1:03d}"
    filename = DOCS / d / f"{number}-{a.title}.md"
    s = (
        template("record.md")
        .replace("@ID@", number)
        .replace("@STATE@", STATES[a.kind])
        .replace("@DATE@", str(TODAY))
        .replace("@BODY@", template(a.kind + ".md").strip())
        .replace("@TITLE@", a.title)
    )
    require(not Path(filename).exists(), "已有同名记录")
    s = s.replace("(README.md)", f"({relative(idx,filename)})")
    b.put(filename, s)
    if START not in b.load(idx):
        print("保留手写索引，需要手工补行", idx)
    sync(b)


def rewrite(s, fn):
    out = []
    fence = None
    for line in s.splitlines(True):
        m = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if m:
            if not fence:
                fence = m[1]
            elif m[1].startswith(fence):
                fence = None
            out.append(line)
        elif fence:
            out.append(line)
        else:
            parts = re.split(r"(`+[^`\n]+`+)", line)
            out.append("".join(x if i % 2 else LINK.sub(fn, x) for i, x in enumerate(parts)))
    return "".join(out)


def local(p, raw):
    v = urlsplit(raw.strip("<>"))
    if v.scheme or v.netloc or not v.path or v.path.startswith("/"):
        return None
    return Path(os.path.normpath(p.parent / unquote(v.path)))


def move(a, b):
    src, dst = safe(a.source), safe(a.destination)
    require(
        src.is_file() and not dst.exists() and src.suffix == dst.suffix == ".md",
        "只处理已有 Markdown 到空闲 Markdown 路径",
    )
    require(
        not reserved(src) and dst not in ENTRIES and dst != INDEX and DOCS in dst.parents,
        "保留入口及配置，目标须在指定文档目录内",
    )
    require(not any(c.startswith(".") or c == "skills" for c in dst.parts), "保留配置和技能目录")
    for p in walk("."):
        if p.suffix.lower() != ".md" or (
            p not in ENTRIES and any(c.startswith(".") or c == "skills" for c in p.parts)
        ):
            continue
        newpath = dst if p == src else p

        def change(m):
            raw = m["url"]
            old = local(p, raw)
            if old is None or (old != src and p != src):
                return m[0]
            target = dst if old == src else old
            require(
                ".." not in target.parts and not target.is_absolute(), f"{p} 外部路径需要单独处理"
            )
            v = urlsplit(raw.strip("<>"))
            ref = url(os.path.relpath(target, newpath.parent))
            return (
                m["prefix"]
                + ref
                + ("?" + v.query if v.query else "")
                + ("#" + v.fragment if v.fragment else "")
            )

        content = read(p)
        updated = rewrite(content, change)
        if updated != content or p == src:
            b.load(p)
            b.put(newpath, updated)
    require(dst in b.data, "未找到可迁移文档")
    log = DOCS / "迁移记录.md"
    b.put(log, (b.load(log) or "# 文档路径变更\n") + f"\n- {TODAY}  `{src}` → `{dst}`\n")
    b.commit(a.apply, src)


def generated(paths):
    rows = []
    for name in sorted(set(paths)):
        p = safe(name)
        require(
            p.suffix == ".py" and p.is_file() and not any(c in name for c in "\n\r`|<>"),
            "需要项目内的 Python 源文件",
        )
        raw = p.read_bytes()
        tree = ast.parse(raw, filename=name)
        items = []
        for obj in tree.body:
            if isinstance(
                obj, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
            ) and not obj.name.startswith("_"):
                items.append((obj.name, obj.lineno))
                if isinstance(obj, ast.ClassDef):
                    items.extend(
                        (obj.name + "." + f.name, f.lineno)
                        for f in obj.body
                        if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))
                        and not f.name.startswith("_")
                    )
        rows.extend(
            [
                f"\n## [{name}]({relative(p,GEN)})",
                f"\nSHA-256 `{hashlib.sha256(raw).hexdigest()}`\n",
            ]
        )
        rows.extend(f"- `{n}` · L{i}" for n, i in items)
    return (
        "# Python 公开定义位置\n\n<!-- sources "
        + json.dumps(sorted(set(paths)), ensure_ascii=False)
        + " -->\n\n静态提取的顶层函数、类和方法。运行行为需另行验证，重新生成会替换此区域。\n"
        + "\n".join(rows)
        + "\n"
    )


GEN = DOCS / "generated/python-api.md"


def generate(a, b):
    s = b.load(GEN)
    require(not GEN.exists() or ("<!-- sources " in s and START in s), "保留已有手写文档")
    b.put(GEN, block(s or START + "\n" + END + "\n", generated(a.files)))
    folder_index(b, "generated")
    sync(b)


def audit(a):
    files = documents()
    data = {p: read(p) for p in files}
    issues = []
    ids = {}
    checked = 0
    counts = collections.Counter()

    def issue(group, p, msg, level="error"):
        issues.append(dict(level=level, group=group, file=str(p), detail=msg))

    if a.index and not data.get(INDEX, "").strip():
        issue("入口", INDEX, "指定导航缺失或为空")
    for entry in ENTRIES:
        if not data.get(entry, "").strip():
            issue("入口", entry, "指定入口缺失或为空")
    if not files:
        issue("范围", ".", "未在所选范围找到 Markdown，按实际入口核对", "review")
    rules = DOCS / "文档管理规范.md"
    prefix = title(data.get(rules, "")).split("文档管理规范")[0].strip()
    if (
        prefix not in ("", "项目", "本项目", "仓库")
        and prefix.casefold()
        not in (Path.cwd().name + " " + title(data.get(Path("README.md"), ""))).casefold()
    ):
        issue("入口", rules, "请核对规范中的项目名 " + prefix, "review")
    for p, s in data.items():
        links_to_index = False

        def check(m):
            nonlocal checked, links_to_index
            dest = local(p, m["url"])
            if dest is not None:
                if dest == INDEX:
                    links_to_index = True
                checked += 1
                if (
                    ".." in dest.parts
                    or dest.is_absolute()
                    or any(x.is_symlink() for x in (dest, *dest.parents))
                ):
                    issue("引用", p, "仓库外或符号链接需另核对", "review")
                elif not dest.exists():
                    issue("引用", p, "缺失 " + str(dest))
            return m[0]

        rewrite(s, check)
        if p in ENTRIES and a.index and not links_to_index:
            issue("入口", p, "未发现到指定导航的直接链接，请核对实际引导方式", "review")
        if START in s or END in s:
            if s.count(START) != 1 or s.count(END) != 1 or s.find(START) > s.find(END):
                issue("索引", p, "托管区域损坏")
        m = ID.match(p.name)
        if m and p.parent == DOCS / KINDS[m[1]] and (MARK in s or a.legacy):
            kind, num, _ = m.groups()
            key = f"{kind}-{num}"
            counts[kind] += 1
            if key in ids:
                issue("编号", p, f"{key} 与 {ids[key]} 冲突")
            ids[key] = p
            if field(s, "编号") and field(s, "编号") != key:
                issue("编号", p, "正文编号不符")
            if not state(s):
                issue("状态", p, "未找到状态", "review")
            idx = DOCS / KINDS[kind] / "README.md"
            if idx not in data and kind == "TASK":
                idx = INDEX
            matches = [
                line
                for line in data.get(idx, "").splitlines()
                if "](" in line and p.name in unquote(line)
            ]
            if not matches:
                issue("索引", p, "未在索引找到记录")
            elif state(s) and not any(state(s) in row for row in matches):
                issue("状态", p, "索引与正文状态需核对", "review")
            if MARK in s:
                if not field(s, "编号"):
                    issue("编号", p, "缺少编号")
                if not title(s).startswith(key + " "):
                    issue("编号", p, "标题不符")
                for k in ("创建日期", "更新日期"):
                    try:
                        require(dt.date.fromisoformat(field(s, k)) <= TODAY, "未来日期")
                    except ValueError:
                        issue("状态", p, k + " 缺失或异常")
                if state(s) not in FINISHED and not field(s, "下一步"):
                    issue("交接", p, "缺少下一步", "review")
                if not field(s, "关键词"):
                    issue("检索", p, "未填写模块或现象关键词", "review")
                if not field(s, "依据"):
                    issue("证据", p, "缺少依据", "error" if state(s) in FINISHED else "review")
                if state(s) == "已被替代" and not field(s, "替代记录"):
                    issue("证据", p, "缺少替代记录")
                if kind == "PLAN":
                    audit_plan(p, s, issue)
            elif state(s) == "已完成" and re.search("待验|待验证|未部署", field(s, "状态")):
                issue("证据", p, "复核完成范围与未执行项", "review")
        checked_on = field(s, "最后核对日期")
        if checked_on:
            try:
                age = (TODAY - dt.date.fromisoformat(checked_on[:10])).days
                if age > a.max_age or age < 0:
                    issue("时效", p, f"核对日期距今 {age} 天，请复核", "review")
            except ValueError:
                issue("时效", p, "缺少可用核对日期", "review")
        elif (
            a.legacy
            and DOCS in p.parents
            and len(p.relative_to(DOCS).parts) > 1
            and p.relative_to(DOCS).parts[0] in ("reference", "standards", "operations")
            and p.name != "README.md"
        ):
            issue("时效", p, "无最后核对日期", "review")
        if p == GEN and START in s:
            try:
                meta = re.search(r"<!-- sources (.+) -->", s)
                require(meta is not None, "缺少来源")
                if s != block(s, generated(json.loads(meta[1]))):
                    issue("时效", p, "源文件或生成内容变化，请重新生成")
            except (OSError, ValueError, TypeError, SyntaxError) as e:
                issue("时效", p, str(e))
    if not any("托管区域损坏" == item["detail"] for item in issues):
        b = Batch()
        sync(b)
        for p in b.data:
            issue("索引", p, "托管内容已过期，运行 sync")
    errors = sum(i["level"] == "error" for i in issues)
    report = dict(
        date=str(TODAY),
        files=len(files),
        links=checked,
        records=dict(counts),
        errors=errors,
        review=len(issues) - errors,
        by_group=dict(collections.Counter(i["group"] for i in issues)),
        findings=issues,
        scope="仅检查所选 Markdown 和适用模板，不证明宿主加载、业务正确或实际部署",
        navigation=str(INDEX),
        entries=list(map(str, ENTRIES)),
        legacy=a.legacy,
    )
    affected = {i["file"] for i in issues}
    report["clean_files"] = sum(str(p) not in affected for p in files)
    if a.compare:
        baseline = json.loads(Path(a.compare).read_text(encoding="utf-8"))
        require(
            isinstance(baseline, dict) and isinstance(baseline.get("findings"), list),
            "需要 audit --json 输出",
        )

        def labels(items):
            return {
                i["file"]
                + " · "
                + i["group"]
                + " · "
                + re.sub(r"距今 -?\d+ 天", "距今若干天", i["detail"])
                for i in items
            }

        old, now = labels(baseline["findings"]), labels(issues)
        report["changes"] = {
            "新增": sorted(now - old),
            "持续": sorted(now & old),
            "本次未发现": sorted(old - now),
        }
    if a.weekly:
        log = Path.home() / "Library" / "Logs" / job_name()
        log.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (log / (str(TODAY) + ".json")).open("x", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
    elif a.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        if "changes" in report:
            print(json.dumps(report["changes"], ensure_ascii=False))
        for i in issues:
            print(i["level"], i["group"], i["file"], i["detail"])
        print(
            f"{len(files)} 份文档 · {checked} 个本地引用 · {errors} 项错误 · {len(issues)-errors} 项待核对"
        )
        print("无发现的文件数", report["clean_files"], "·", report["scope"])
    return int(bool(errors or a.strict and issues))


def audit_plan(p, s, issue):
    for k in ("实现", "本地测试", "联调", "部署", "验收"):
        v = field(s, k)
        if not v:
            issue("证据", p, "缺少 " + k)
        elif v.split()[0] in ("已完成", "通过", "不适用"):
            if len(v.split()) < 2:
                issue("证据", p, k + " 缺少证据或排除理由")
        elif state(s) == "已完成":
            issue("证据", p, k + " 未关闭")
    needed = set(re.findall(r"^\s*[-*]\s+\[(R\d+)\]", s, re.M))
    rows = set()
    for row in re.findall(r"^\|\s*R\d+\s*\|.*", s, re.M):
        cols = [x.strip() for x in row.strip().strip("|").split("|")]
        if cols[0] not in needed or cols[0] in rows:
            issue("一致性", p, "无对应需求或重复 " + cols[0])
        rows.add(cols[0])
        if (
            len(cols) != 4
            or any(v in ("", "—", "待补") for v in cols[:3])
            or (state(s) == "已完成" and (len(cols) < 4 or not cols[3].startswith("通过 ")))
        ):
            issue("一致性", p, cols[0] + " 缺少实施、验证方法或通过证据")
    if needed - rows:
        issue("一致性", p, "未覆盖需求 " + ",".join(sorted(needed - rows)))
    if not needed and state(s) not in ("草案", "已取消", "已被替代"):
        issue("一致性", p, "无可追踪需求")


def discover(a):
    if a.cmd == "inventory":
        for p in walk("."):
            if p.suffix.lower() not in (".md", ".mdx", ".rst", ".adoc"):
                continue
            guess = "人工判断"
            if reserved(p):
                guess = "保留就近入口或配置"
            elif (
                DOCS in p.parents
                and len(p.relative_to(DOCS).parts) > 1
                and p.relative_to(DOCS).parts[0] in DIRS
            ):
                guess = "已归类"
            else:
                for pattern, target in [
                    ("需求|PRD", "requirements"),
                    ("计划|方案", "plans"),
                    ("规范", "standards"),
                    ("部署|恢复", "operations"),
                    ("接口|API", "reference"),
                    ("测试|验收", "testing"),
                    ("故障|复盘", "lessons-learned"),
                    ("决策", "decisions"),
                ]:
                    if re.search(pattern, p.name, re.I):
                        guess = "候选用途 " + DIRS[target]
                        break
            print(f"{guess}\t{p}")
        return
    ranked = []
    for p in documents():
        if p == INDEX or p.name == "README.md":
            continue
        s = read(p).casefold()
        heading = (p.stem + " " + field(s, "关键词") + " " + title(s)).casefold()
        score = sum(5 * (t.casefold() in heading) + (t.casefold() in s) for t in a.terms)
        if score:
            ranked.append((-score, str(p)))
    for _, name in sorted(ranked)[: a.limit]:
        print(name, field(read(name), "状态"))


def job_name():
    return "local.project-memory." + hashlib.sha256(str(Path.cwd()).encode()).hexdigest()[:12]


def schedule():
    label = job_name()
    dest = Path.home() / "Library" / "Logs" / (label + ".err")
    job = {
        "Label": label,
        "ProgramArguments": [
            sys.executable,
            "-I",
            "-B",
            str(HERE),
            "audit",
            str(Path.cwd()),
            "--weekly",
            *(["--index", str(INDEX)] if INDEX != DEFAULT_INDEX else []),
            *(arg for path in ENTRIES for arg in ["--entry", str(path)]),
        ],
        "StartCalendarInterval": {"Weekday": 1, "Hour": 9, "Minute": 0},
        "StandardErrorPath": str(dest),
    }
    print(plistlib.dumps(job).decode(), end="")


def main():
    global INDEX, DOCS, ENTRIES, GEN
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="cmd", required=True)

    def command(name, desc, write=False):
        p = subs.add_parser(name, help=desc)
        p.add_argument("root", type=Path, help="项目根目录")
        p.add_argument(
            "--entry",
            action="append",
            default=[],
            help="由调用方选定的项目 Markdown 入口，可重复。省略时不生成宿主入口",
        )
        p.add_argument("--index", help="项目知识导航相对路径，脚本示例布局为 docs/README.md")
        if write:
            p.add_argument("--apply", action="store_true", help="执行，缺省只预览")
        return p

    p = command("init", "创建缺失结构，保留原文件", True)
    p.add_argument("--mode", choices=["minimal", "standard", "light"], default="minimal")
    p.add_argument("--extend", action="store_true", help="若已有根入口缺少导航，在末尾补充")
    p.add_argument("--name", help="新建 README 使用的项目名")
    command("inventory", "列出仓库文档和候选分类")
    p = command("move", "迁移一个 Markdown 并更新相对引用", True)
    p.add_argument("source")
    p.add_argument("destination")
    p = command("new", "新增编号记录", True)
    p.add_argument("kind", choices=KINDS)
    p.add_argument("title")
    p = command("search", "按主题与关键词检索")
    p.add_argument("terms", nargs="+")
    p.add_argument("--limit", type=int, default=12)
    command("sync", "更新带标记的索引和状态", True)
    p = command("generate", "从指定 Python 源文件生成公开定义索引", True)
    p.add_argument("files", nargs="+")
    p = command("audit", "检查结构和证据完整性")
    p.add_argument("--strict", action="store_true")
    p.add_argument("--legacy", action="store_true", help="按旧版中文编号规范额外检查未标记的记录")
    p.add_argument("--compare", help="对比之前的 JSON 报告，文件路径相对项目根目录")
    p.add_argument("--json", action="store_true")
    p.add_argument("--weekly", action="store_true", help="定期任务专用，向用户日志目录保存当日快照")
    p.add_argument("--max-age", type=int, default=90)
    command("schedule", "输出每周审计的 macOS launchd 配置，不注册")
    a = parser.parse_args()
    os.chdir(a.root)
    require(Path.cwd() != Path("/") and Path.cwd() != Path.home(), "选择项目目录")
    INDEX = safe(a.index or DEFAULT_INDEX)
    DOCS = INDEX.parent
    GEN = DOCS / "generated/python-api.md"
    ENTRIES = tuple(dict.fromkeys(safe(path) for path in a.entry))
    require(
        all(p.suffix.lower() == ".md" for p in (INDEX, *ENTRIES)),
        "脚本仅处理 Markdown，其他配置由宿主按实际格式维护",
    )
    require(INDEX not in ENTRIES, "共享导航和宿主入口不能是同一文件。单入口请省略 --entry")
    if a.cmd == "init" and a.mode != "minimal":
        require(
            INDEX.name not in ("STATUS.md", "tech-debt.md", "文档管理规范.md", "迁移记录.md"),
            "请避免导航与模板文件重名",
        )
        require(
            not any(
                p in (GEN, DOCS / "STATUS.md", DOCS / "tech-debt.md", DOCS / "文档管理规范.md")
                or (p.parent.parent == DOCS and p.parent.name in DIRS and p.name == "README.md")
                for p in ENTRIES
            ),
            "入口与托管模板位置重叠",
        )
    if a.cmd == "init":
        a.name = a.name or Path.cwd().name
        require("\n" not in a.name and "\r" not in a.name, "项目名称不能换行")
    if a.cmd == "audit":
        return audit(a)
    if a.cmd == "schedule":
        return schedule()
    if a.cmd in ("inventory", "search"):
        return discover(a)
    b = Batch()
    if a.cmd == "move":
        return move(a, b)
    if a.cmd == "sync":
        sync(b)
    else:
        {"init": init, "new": new, "generate": generate}[a.cmd](a, b)
    b.commit(a.apply)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, SyntaxError, RuntimeError, KeyError, TypeError) as e:
        sys.exit(f"操作中止 · {e}")
