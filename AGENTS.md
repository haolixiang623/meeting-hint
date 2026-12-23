# AGENTS.md（常驻上下文，只留非可推断信息）

> 与 docs/constitution.md 分工：本文件是常驻入口（命令、硬边界、指针）；constitution 是宪法，冲突时 constitution 优先。预算建议线 ≤200 行 / ≤12000 字符（推断，待定标），CI 用 tools/context-budget-check.py 检查。

## 命令（确切写法）
- 断链检查：`python3 tools/link-check.py .`
- 上下文预算：`python3 tools/context-budget-check.py AGENTS.md docs/constitution.md`
- 本体触发声明：`python3 tools/ontology-trigger-check.py --active-only tasks`
- 门禁自测：`python3 tools/context-budget-check.py --self-test && python3 tools/link-check.py --self-test && python3 tools/ontology-trigger-check.py --self-test`
- 构建/单测/评测：尚无代码与评测集，首个功能落地时在此登记确切命令（见 evals/README.md）

## 硬边界（不可违背）
- 只改任务卡 allowed_paths 内的文件
- 不改测试凑绿；测试与评测集改动走单独 PR 人审
- 不引入白名单外依赖；新依赖先说明理由等人批，防包幻觉
- 不提交密钥、真实数据；示例数据必须合成/脱敏
- 合并前 CI checks 必须全绿；花钱、对外联系、签约先停下等人确认
- `.github/workflows/` 与 docs/constitution.md 变更走单独 PR

## 非可推断约定与指针
- 项目用途尚未定版，不要臆造业务功能；用途补充后再走需求五步建首个规格
- 指针：功能规格在 `docs/specs/`；结构化需求单在 `docs/requirements/`；ADR 在 `docs/decisions/`；任务卡在 `tasks/`（执行前确认 allowed_paths）；评测集在 `evals/`（只读）；模板在 `docs/templates/`；不可违背原则见 `docs/constitution.md`
- 供给规矩（默认 B 方式，指针式按需检索）：给任务上下文只给路径 + 为什么读，用到再读相关节；禁止任务开始时预载长文档全文；大日志、大文件走子 agent 隔离，只回摘要与指针

## 交付标准
- 验收命令全部跑通并贴出结果
- 说明改了什么、没改什么、风险点；与规格不一致处显式标注
- 决策披露三行，空写「无」不许省略：decisions / assumptions / skipped
