---
id: T-001
status: done
---

# 任务卡：接入铸剑行动（门禁与模板初始版）

- 追溯：Theo 指令「这个项目接入铸剑行动」（2026-12-23）
- 执行 agent：Muse 子 agent；终审人：Theo；PR：初始提交直推 main（空仓无分支可 PR），后续走 PR
- allowed_paths：全仓初始文件（README/AGENTS/docs/tasks/evals/tools/.github/workflows/LICENSE/CONTRIBUTING/SECURITY/.gitignore）
- 禁止修改：无（初始接入）

## 目标
空仓接入铸剑最小试点：常驻上下文、constitution、任务卡与需求/规格/ADR 模板、评测集说明、三件门禁工具与 CI 硬门禁，全部真实可跑。

## 本体触发评估（必填，C-13）
- 结论：不走
- 需求单链接：无
- 理由：纯工程接入，无业务判定；项目用途待补充，首个功能需求再评估触发
- 到期回收：无

## Acceptance Criteria（验收标准）
- [x] AGENTS.md / docs/constitution.md 落地，上下文预算检查通过
- [x] 任务卡模板含 allowed_paths、verify_commands、本体触发声明、决策披露三行
- [x] 三件门禁工具入仓且自测全绿；断链检查无断链
- [x] CI ci-gates 在远端跑绿（gates + gitleaks）
- [x] 沉淀物（C-11）：门禁工具与 CI 本身即沉淀物

## 验收命令 verify_commands
```bash
python3 tools/link-check.py .
python3 tools/context-budget-check.py AGENTS.md docs/constitution.md
python3 tools/ontology-trigger-check.py --active-only tasks
python3 tools/context-budget-check.py --self-test
python3 tools/link-check.py --self-test
python3 tools/ontology-trigger-check.py --self-test
```

## 交付说明
见初始提交与 CI run；决策披露三行见交付汇报。
