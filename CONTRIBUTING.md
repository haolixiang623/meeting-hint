# 参与贡献

先读 [README.md](README.md)、[AGENTS.md](AGENTS.md) 与 [docs/constitution.md](docs/constitution.md)。

1. 变更走任务卡（`tasks/`，模板 `tasks/_template.md`）：allowed_paths、验收命令、本体触发声明必填。
2. CI ci-gates 必须绿：断链、上下文预算、本体触发声明、密钥扫描。本地先跑 AGENTS.md 里的门禁命令。
3. 硬门禁不降门槛凑绿：检查红了改内容，不改检查口径；确需调整门禁范围单独开 PR 写明理由。
4. 证据标注：主张区分实证 / 厂商口径 / 推断，未验证如实标注。
5. 流程：任务卡 → PR（小步、单一主题）→ CI 绿 → 合并。
