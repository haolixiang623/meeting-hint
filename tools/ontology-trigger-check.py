#!/usr/bin/env python3
"""本体触发评估声明检查（零依赖，仅 Python 3 标准库）。

硬门禁查的是「必须声明」，不是「必须走五步」：每张功能任务卡须有
「本体触发评估」栏（constitution C-13），三选一填实——
  - 走五步：须附结构化需求单链接或路径；
  - 不走：须写明理由（如纯技术重构、数据配置类变更）；
  - 豁免：须写明理由与到期回收日期（YYYY-MM-DD，过期未回收判红）。
缺栏、结论非法、占位符未填（<...>）、必填项空填，一律判红。

任务卡格式（见 playbook/templates/task-card.md）：
  ## 本体触发评估（必填，C-13）
  - 结论：走五步|不走|豁免
  - 需求单链接：<链接或路径，其余结论写「无」>
  - 理由：<一句话，其余结论写「无」>
  - 到期回收：<YYYY-MM-DD，其余结论写「无」>

用法：
  ontology-trigger-check.py <任务卡文件或目录> [...]  # 目录递归扫 .md
  ontology-trigger-check.py --active-only <目录>     # 只查未完成卡（frontmatter
                                                     # status 非 done/cancelled；
                                                     # 无 status 的索引文件跳过）
  ontology-trigger-check.py --self-test              # 好/坏样本证明能绿也能红

退出码：0 全部通过；1 有违规；2 用法/读取错误。
违规逐条输出：文件: 问题
"""

import argparse
import io
import re
import sys
import tempfile
from datetime import date
from pathlib import Path

SECTION_RE = re.compile(r"^##\s+本体触发评估", re.M)
FIELD_RE = {
    "结论": re.compile(r"^[-*]\s*结论[:：]\s*(.*?)\s*$", re.M),
    "需求单链接": re.compile(r"^[-*]\s*需求单链接[:：]\s*(.*?)\s*$", re.M),
    "理由": re.compile(r"^[-*]\s*理由[:：]\s*(.*?)\s*$", re.M),
    "到期回收": re.compile(r"^[-*]\s*到期回收[:：]\s*(.*?)\s*$", re.M),
}
CONCLUSIONS = ("走五步", "不走", "豁免")
PLACEHOLDER_RE = re.compile(r"<[^>]*>")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SKIP_DIRS = {".git", ".hg", ".svn", "node_modules", "__pycache__"}


def is_blank(value):
    """空填判定：空、「无」、或仍含 <...> 占位符。"""
    if value is None:
        return True
    v = value.strip().strip("`")
    return v in ("", "无") or bool(PLACEHOLDER_RE.search(v))


def extract_section(text):
    m = SECTION_RE.search(text)
    if not m:
        return None
    rest = text[m.end():]
    nxt = re.search(r"^##\s", rest, re.M)
    return rest[:nxt.start()] if nxt else rest


def check_text(text, today=None):
    """返回问题列表，空列表即通过。"""
    today = today or date.today()
    section = extract_section(text)
    if section is None:
        return ["缺「本体触发评估」栏（C-13：缺声明不得开工/合并）"]
    fields = {}
    for name, rx in FIELD_RE.items():
        m = rx.search(section)
        fields[name] = m.group(1).strip() if m else None

    problems = []
    conclusion = fields["结论"]
    if is_blank(conclusion):
        problems.append("结论未填（占位符/空填视为缺声明）")
        return problems
    conclusion = conclusion.strip("`「」")
    if conclusion not in CONCLUSIONS:
        problems.append(f"结论非法：{conclusion!r}（须三选一：{'/'.join(CONCLUSIONS)}）")
        return problems

    if conclusion == "走五步":
        if is_blank(fields["需求单链接"]):
            problems.append("结论「走五步」但需求单链接未填")
    if conclusion in ("不走", "豁免"):
        reason = fields["理由"]
        if is_blank(reason) or len(reason.strip()) < 4:
            problems.append(f"结论「{conclusion}」但理由未填或过短")
    if conclusion == "豁免":
        due = (fields["到期回收"] or "").strip().strip("`")
        if is_blank(due) or not DATE_RE.match(due):
            problems.append("结论「豁免」但到期回收日期未填或格式非 YYYY-MM-DD")
        else:
            try:
                due_date = date.fromisoformat(due)
            except ValueError:
                problems.append(f"到期回收日期无效：{due}")
            else:
                if due_date < today:
                    problems.append(f"豁免已过期未回收：到期 {due}（视为违规，补走五步或重新申请）")
    return problems


def iter_task_cards(paths):
    for p in paths:
        path = Path(p)
        if path.is_dir():
            for f in sorted(path.rglob("*.md")):
                if not any(part in SKIP_DIRS for part in f.parts):
                    yield f
        else:
            yield path


STATUS_RE = re.compile(r"^status[:：]\s*(\S+)\s*$", re.M)
DONE_STATUSES = {"done", "cancelled", "canceled", "closed"}


def card_status(text):
    """取 frontmatter 里的 status；无 frontmatter/status 返回 None。"""
    if not text.startswith("---"):
        return None
    end = text.find("\n---", 3)
    head = text[:end] if end > 0 else text[:2000]
    m = STATUS_RE.search(head)
    return m.group(1).strip("\"'").lower() if m else None


def run(paths, out=sys.stdout, active_only=False):
    files = list(iter_task_cards(paths))
    if not files:
        print("没有可检查的任务卡文件", file=sys.stderr)
        return 2
    bad = 0
    checked = 0
    skipped = 0
    for f in files:
        try:
            text = f.read_text(encoding="utf-8")
        except OSError as e:
            print(f"{f}: 读取失败 {e}", file=sys.stderr)
            return 2
        if active_only:
            status = card_status(text)
            if status is None or status in DONE_STATUSES:
                skipped += 1
                continue
        checked += 1
        for problem in check_text(text):
            print(f"{f}: {problem}", file=out)
            bad += 1
    suffix = f"（跳过已完成/非任务卡 {skipped} 个）" if active_only else ""
    if bad:
        print(f"本体触发评估检查未通过：{bad} 处违规 / {checked} 张任务卡{suffix}",
              file=out)
        return 1
    print(f"本体触发评估检查通过：{checked} 张任务卡声明齐全{suffix}", file=out)
    return 0


CARD = """# 任务卡：示例

## 本体触发评估（必填，C-13）
- 结论：{conclusion}
- 需求单链接：{link}
- 理由：{reason}
- 到期回收：{due}

## 目标
示例
"""

SELF_TEST_CASES = [
    # (名称, 卡文本, 期望通过)
    ("走五步带链接", CARD.format(conclusion="走五步",
     link="[需求单](docs/requirements/REQ-1.md)", reason="无", due="无"), True),
    ("不走带理由", CARD.format(conclusion="不走", link="无",
     reason="纯技术重构，无业务判定变更", due="无"), True),
    ("豁免带理由与未来日期", CARD.format(conclusion="豁免", link="无",
     reason="上线窗口紧，先手工核对判定", due="2999-01-01"), True),
    ("缺评估栏", "# 任务卡：示例\n\n## 目标\n示例\n", False),
    ("模板占位符未填", CARD.format(conclusion="<走五步|不走|豁免>",
     link="<链接>", reason="<理由>", due="<YYYY-MM-DD>"), False),
    ("结论非法", CARD.format(conclusion="看情况", link="无",
     reason="无", due="无"), False),
    ("走五步无链接", CARD.format(conclusion="走五步", link="无",
     reason="无", due="无"), False),
    ("不走无理由", CARD.format(conclusion="不走", link="无",
     reason="无", due="无"), False),
    ("豁免无日期", CARD.format(conclusion="豁免", link="无",
     reason="先上线再说，判定手工核", due="无"), False),
    ("豁免日期格式错", CARD.format(conclusion="豁免", link="无",
     reason="先上线再说，判定手工核", due="下个月"), False),
    ("豁免已过期", CARD.format(conclusion="豁免", link="无",
     reason="先上线再说，判定手工核", due="2000-01-01"), False),
]


def self_test(out=sys.stdout):
    failures = 0
    with tempfile.TemporaryDirectory() as td:
        for i, (name, text, expect_pass) in enumerate(SELF_TEST_CASES):
            problems = check_text(text)
            ok = (not problems) == expect_pass
            print(f"{'PASS' if ok else 'FAIL'} {name}"
                  + ("" if ok else f"（问题：{problems}）"), file=out)
            failures += 0 if ok else 1
            # 顺带验证文件级入口对单文件样本的退出码
            f = Path(td) / f"card-{i}.md"
            f.write_text(text, encoding="utf-8")
            rc = run([str(f)], out=io.StringIO())
            if (rc == 0) != expect_pass:
                print(f"FAIL {name}（文件级退出码 {rc}）", file=out)
                failures += 1
        # --active-only：done 卡与无 status 索引文件跳过，ready 卡照查
        active_cases = [
            ("active-only 跳过 done 无声明卡",
             "---\nid: T-1\nstatus: done\n---\n# 旧卡\n", 0),
            ("active-only 跳过无 status 索引",
             "# BOARD\n索引\n", 0),
            ("active-only ready 无声明判红",
             "---\nid: T-2\nstatus: ready\n---\n# 新卡\n", 1),
            ("active-only review 有声明判绿",
             "---\nid: T-3\nstatus: review\n---\n"
             + CARD.format(conclusion="不走", link="无",
                           reason="纯技术重构，无业务判定变更", due="无"), 0),
        ]
        for name, text, expect_rc in active_cases:
            f = Path(td) / "active.md"
            f.write_text(text, encoding="utf-8")
            rc = run([str(f)], out=io.StringIO(), active_only=True)
            ok = rc == expect_rc
            print(f"{'PASS' if ok else 'FAIL'} {name}"
                  + ("" if ok else f"（退出码 {rc}，期望 {expect_rc}）"), file=out)
            failures += 0 if ok else 1
    print(f"自测{'全过' if failures == 0 else f'{failures} 处失败'}"
          f"：{len(SELF_TEST_CASES)} 组样本（绿 3 / 红 8）+ active-only 4 组",
          file=out)
    return 0 if failures == 0 else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="本体触发评估声明检查（C-13）")
    ap.add_argument("paths", nargs="*", help="任务卡文件或目录（目录递归扫 .md）")
    ap.add_argument("--self-test", action="store_true",
                    help="临时样本自测，证明能绿也能红")
    ap.add_argument("--active-only", action="store_true",
                    help="只查未完成卡（frontmatter status 非 done/cancelled）")
    args = ap.parse_args(argv)
    if args.self_test:
        return self_test()
    if not args.paths:
        ap.error("至少给一个任务卡文件/目录，或用 --self-test")
    return run(args.paths, active_only=args.active_only)


if __name__ == "__main__":
    sys.exit(main())
