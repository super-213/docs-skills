# docs-skills 协作入口

- 先读[仓库协作指南](docs/README.md)，续办时查看[当前交接](docs/STATUS.md)和 `git status --short -uall`。保留其他人的改动，包括未跟踪文件。
- 用中文维护说明。修改 Skill 时以仓库内的 `skills/<名称>/` 为准。该目录面向使用者，仓库内部的流程和进度留在 `docs/`。
- 在仓库根目录运行 `python3 -I -B scripts/check_docs.py`。测试会写入的命令时用临时项目。只读审计按指南选择只读命令。
- 交付时说明改动、实测结果和未验证范围。跨会话的工作更新原交接项。
