# 可选的 Markdown 工具

只有当项目适合这些操作时才使用。优先沿用项目原有工具、目录、语言、配置和工作流。以下例子采用相对于技能目录的 `scripts/memory.py`（Python 3.9+，标准库）。把 `$PM` 设为实际脚本路径，`$ROOT` 设为项目根目录。不要根据客户端名称推断安装路径。

## 入口与知识位置

```sh
python3 -I -B "$PM" inventory "$ROOT"
python3 -I -B "$PM" init "$ROOT" --index handbook/start.md
python3 -I -B "$PM" init "$ROOT" --index handbook/start.md --entry "$ENTRY" --extend --apply
python3 -I -B "$PM" audit "$ROOT" --index handbook/start.md --entry "$ENTRY"
```

- 写命令默认预览路径，追加 `--apply` 才写入仓库。init 默认仅补一份精简导航，已存在则保留。按实际情况填写关键约束、现有验证方法和最有用的链接。入口与导航是同一文件时只传 --index。
- `--entry` 仅接受调用者明确选择的项目 Markdown 文件，可重复指定。已有入口仅在 --extend 时追加简短导航。未指定时不猜测或新建宿主入口。复杂 front matter、导入指令和非 Markdown 配置由对应环境处理。不要将普通文本写入结构化配置。
- `--index` 指定共享导航文件，其所在目录是工具的文档范围。所有相关命令使用相同参数。未指定时工具按示例路径 `docs/README.md` 查找。实际项目也可以完全不用这个布局。项目根下的单文件导航适合精简模式。
- 只有项目希望采用中文模板时才选 `init --mode standard`（分类目录）或 `--mode light`（事项记录），两者包含状态与债务清单。宿主入口仍由调用者决定。托管注释之间的内容可由 sync 重建，手写说明放在区域外。

## 按需选择命令

以下示例省略了项目特有的 --index 和 --entry，文件路径相对项目根目录。

```sh
python3 -I -B "$PM" search "$ROOT" 超时 调参
python3 -I -B "$PM" move "$ROOT" notes/接口.md docs/reference/服务接口.md
python3 -I -B "$PM" new "$ROOT" PLAN 保持旧请求兼容
python3 -I -B "$PM" generate "$ROOT" src/api.py src/model.py
python3 -I -B "$PM" sync "$ROOT"
python3 -I -B "$PM" audit "$ROOT" --json --max-age 90
python3 -I -B "$PM" audit "$ROOT" --compare /path/to/previous.json --json
```

- move 处理单个 Markdown 文件及常见本地相对链接，保留迁移路径。手工复核代码、站点路由、复杂嵌套链接、锚点和外部引用。不要用它迁移宿主入口或配置。
- new 只用于选择了编号模板的项目，支持 PLAN、LL、ADR、TASK。计划模板用 `- [R1] 要求` 对应一行四列的实施与验收表。完成时结果以 `通过 ` 开头并附依据。分项可填 `通过 证据`、`已完成 证据` 或 `不适用 理由`。这些格式仅供模板解析。其他项目沿用自己的证据表达方式。
- generate 依据显式传入的完整 Python 文件清单从 AST 提取公开定义位置，重建 generated/python-api.md 的托管区域，不执行目标代码。动态接口另行核实。
- audit 默认只读，检查根目录、指定入口和文档树内常见 Markdown 相对链接。同时指定 --index 与 --entry 时，缺少直接链接会提示复核，间接引用和自动加载需由宿主核实。编号和证据检查针对主动采用模板的记录。--legacy 扩展到旧版中文编号与日期约定。--strict 将待复核也视为非零退出。报告只覆盖实际扫描范围。
- 定时任务优先使用现有平台调用 audit --json。可选的 macOS 示例 `schedule "$ROOT"` 仅输出每周一上午 9 点的 launchd 配置，按需要调整时间，并核对命令及作用域。注册前用 plutil -lint 检查。授权后用 launchctl bootstrap 加载到用户域，停用用 bootout。--weekly 在用户日志目录下按任务标识保存日期命名的 JSON，同日不覆盖。
