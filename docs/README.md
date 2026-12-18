# docs-skills 协作指南

[当前交接](STATUS.md) · [使用说明](../README.md) · [Agent 入口](../AGENTS.md)

本仓库维护可单独分发的 Skill。接手时先看相关交接项，再用 `git status --short -uall` 和 `git diff` 核对工作区。未跟踪文件需直接阅读。多人同时工作时先划分改动范围，合并前重读共享文件，指定一人汇总验证结果。

## 按任务找依据

调整设计前先看[核心设计原则与取舍](decisions/ADR-001-项目记忆核心设计原则.md)。要判断新会话能否正确接手，使用[行为评估场景与案例](testing/project-memory行为评估.md)。

| 要做的事 | 修改位置与复核重点 |
| --- | --- |
| 调整适用场景或使用示例 | [根 README](../README.md) 面向使用者。预测服务是演示，仓库不提供该接口。规划中的 Skill 与已有能力分开写。 |
| 修改通用工作记忆 | [work-memory 主文](../skills/work-memory/SKILL.md)须能在只有对话的场景下独立使用。[跨行业实例](../skills/work-memory/references/examples.md)提供可选的检查思路。复核[项目线索判断、交接与披露场景](testing/work-memory行为评估.md)。 |
| 修改软件项目记忆 | 从 [project-memory 主文](../skills/project-memory/SKILL.md) 进入。主文保留独立可用的最小流程，细节按需放入[采用与迁移](../skills/project-memory/references/adoption.md)、[实施与交接](../skills/project-memory/references/work.md)或[审计与反馈](../skills/project-memory/references/audit.md)。 |
| 修改命令、默认路径或写入行为 | 对照 [memory.py](../skills/project-memory/scripts/memory.py) 的参数定义、实际输出与[工具说明](../skills/project-memory/references/tools.md)。脚本使用 Python 3.9+ 标准库，使用 Skill 本身无需运行脚本。 |
| 修改生成的文档 | 编辑[模板源文件](../skills/project-memory/assets/)，复核脚本中的占位符替换、索引和审计逻辑。检查渲染后的项目，保留用户手写内容。 |
| 增加独立 Skill | 以 `skills/<名称>/SKILL.md` 为入口，配套资料放在同一目录内。更新根 README 和[仓库检查](../scripts/check_docs.py)的覆盖范围。 |

现行约定在对应正文维护一份。仓库内部说明可以链接 Skill，分发目录内的相对链接应在单独复制后仍然可用。核对差异时区分仓库源码、个人安装副本和宿主实际加载的版本。

## 在仓库根目录验证

常规修改后运行以下命令。需要 Python 3.9+，无需安装依赖。

```sh
python3 -I -B scripts/check_docs.py
```

检查先审计本仓库的两个入口与独立 Skill 内部的链接，再运行[工具回归测试](../tests/test_project_memory.py)。测试只在临时项目中写入。成功时输出“文档检查通过”。失败时按阶段和用例名排查，修正源文件后重跑。

- 改入口或默认行为时，关注未指定入口、多个入口共享自定义导航、保留已有配置、预览与重复执行。
- 改计划或交接时，关注本地验证与验收范围、缺失依据、关闭事项后保留历史索引。改迁移或技术参考时，关注相对链接、写入边界和来源变更。
- 需要单独复现时可以运行 `python3 -I -B tests/test_project_memory.py -v Memory.test_no_implicit_entry_in_any_mode`，替换最后的测试名即可。

只读审计可按范围单独运行以下命令。

```sh
python3 -I -B skills/project-memory/scripts/memory.py audit . --index docs/README.md --entry AGENTS.md --entry README.md --strict
python3 -I -B skills/project-memory/scripts/memory.py audit skills/project-memory --index references/tools.md --strict
python3 -I -B skills/project-memory/scripts/memory.py audit skills/work-memory --index references/examples.md --entry SKILL.md --strict
```

第一条检查根目录和 `docs/`，包括两个入口到本指南的直接链接。后两条分别以各 Skill 自身为根，覆盖 `SKILL.md` 和 `references/`。模板中的 `@INDEX@`、`STATUS.md` 等目标在生成项目时才确定，直接审计源模板会误报。

结构检查不判断文字是否准确。改动说明时，选一条真实请求，从入口走到依据和预期结果。改动命令时，额外在临时项目回放受影响的参数和失败场景。宿主自动加载、安装和发布分别需要对应环境的证据。

## 何时留下交接

小改动随交付说明结果即可。需要跨会话继续、等待外部验证或保留长期取舍时，更新[当前交接](STATUS.md)中的同一事项，写明范围、依据、已验证结果、阻塞和下一步。多阶段任务可在 `docs/` 下按主题单独成文，在交接处链接原文。完成后移出进行中列表，把仍然有效的约束写回上表对应位置。
