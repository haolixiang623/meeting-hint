#!/usr/bin/env python3
"""Markdown 相对链接断链检查（零依赖，仅 Python 3 标准库）。

扫描给定目录（默认当前目录）下所有 .md 文件的相对链接：
  - 忽略 http/https/mailto 等带 scheme 的链接、协议相对链接（//...）、
    站点绝对路径（/...）与纯锚点（#...）；
  - 剥离链接锚点（#...）后，相对链接所在文件目录检查目标是否存在
    （文件或目录均可，%XX 编码先解码）；
  - 围栏代码块与行内代码中的示例链接不检查；
  - 支持行内链接 [text](path "title")、图片 ![alt](path)、
    尖括号目标 [text](<path with spaces>) 与引用式链接定义 [id]: path。

用法：
  link-check.py [目录]        # 默认当前目录
  link-check.py --self-test   # 临时目录构造好/坏样本，证明能绿也能红

退出码：0 无断链；1 有断链；2 用法/读取错误。
断链逐条输出：文件:行号 -> 目标
"""

import argparse
import io
import re
import sys
import tempfile
from pathlib import Path
from urllib.parse import unquote

SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
INLINE_CODE_RE = re.compile(r"(`+)(.+?)\1")
FENCE_RE = re.compile(r"^\s*(```+|~~~+)")
REF_DEF_RE = re.compile(r"^\s{0,3}\[(?!\^)[^\]]+\]:\s*(<[^>]+>|\S+)")
SKIP_DIRS = {".git", ".hg", ".svn", "node_modules", "__pycache__"}


def iter_inline_targets(line):
    """Yield raw link targets from inline links/images on one line."""
    i = 0
    while True:
        start = line.find("](", i)
        if start < 0:
            return
        j = start + 2
        # Skip whitespace after '('
        while j < len(line) and line[j] in " \t":
            j += 1
        if j < len(line) and line[j] == "<":
            end = line.find(">", j + 1)
            if end < 0:
                return
            yield line[j + 1:end]
            i = end + 1
            continue
        # Bare target: read until whitespace or the matching ')',
        # allowing one level of balanced parentheses in the path.
        depth = 0
        k = j
        while k < len(line):
            ch = line[k]
            if ch == "(":
                depth += 1
            elif ch == ")":
                if depth == 0:
                    break
                depth -= 1
            elif ch in " \t" and depth == 0:
                break
            k += 1
        if k > j:
            yield line[j:k]
        i = max(k, start + 2)


def extract_targets(line):
    """All raw link targets on a line (inline + reference definition)."""
    targets = list(iter_inline_targets(line))
    m = REF_DEF_RE.match(line)
    if m:
        raw = m.group(1)
        targets.append(raw[1:-1] if raw.startswith("<") else raw)
    return targets


def is_ignored(target):
    return (
        not target
        or target.startswith("#")          # 纯锚点
        or target.startswith("//")         # 协议相对
        or target.startswith("/")          # 站点绝对路径，非相对链接
        or bool(SCHEME_RE.match(target))   # http/https/mailto/tel/... 等
    )


def check_file(md_path, root):
    """返回 (断链列表, 已检查相对链接数)；断链为 '文件:行号 -> 目标'。"""
    broken, checked = [], 0
    try:
        text = md_path.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        raise OSError(f"无法读取 {md_path}: {e}") from e
    try:
        display = str(md_path.relative_to(root))
    except ValueError:
        display = str(md_path)

    fence_char, fence_len = None, 0
    for lineno, line in enumerate(text.splitlines(), start=1):
        fence = FENCE_RE.match(line)
        if fence:
            marker = fence.group(1)
            if fence_char is None:
                fence_char, fence_len = marker[0], len(marker)
                continue
            # 闭合围栏须同字符且长度不小于开围栏（```` 内含 ``` 不误闭合）
            if marker[0] == fence_char and len(marker) >= fence_len:
                fence_char, fence_len = None, 0
                continue
        if fence_char is not None:
            continue
        # 行内代码里的示例链接不算真链接
        line = INLINE_CODE_RE.sub("", line)
        for target in extract_targets(line):
            if is_ignored(target):
                continue
            path_part = target.split("#", 1)[0].split("?", 1)[0]
            if not path_part:  # 剥离锚点后为空，即纯锚点
                continue
            checked += 1
            resolved = md_path.parent / unquote(path_part)
            if not resolved.exists():
                broken.append(f"{display}:{lineno} -> {target}")
    return broken, checked


def find_md_files(root):
    if root.is_file():
        return [root] if root.suffix.lower() == ".md" else []
    files = []
    for p in sorted(root.rglob("*")):
        if any(part in SKIP_DIRS for part in p.relative_to(root).parts):
            continue
        if p.is_file() and p.suffix.lower() == ".md":
            files.append(p)
    return files


def run_check(root, out=sys.stdout):
    root = Path(root)
    if not root.exists():
        print(f"ERROR 路径不存在: {root}", file=out)
        return 2
    if root.is_file() and root.suffix.lower() != ".md":
        print(f"ERROR 不是 .md 文件或目录: {root}", file=out)
        return 2
    scan_root = root if root.is_dir() else root.parent
    md_files = find_md_files(root)
    broken, checked = [], 0
    try:
        for md in md_files:
            file_broken, file_checked = check_file(md, scan_root)
            broken.extend(file_broken)
            checked += file_checked
    except OSError as e:
        print(f"ERROR {e}", file=out)
        return 2
    for item in broken:
        print(item, file=out)
    if broken:
        print(f"结果：红，{len(broken)} 条断链"
              f"（扫描 {len(md_files)} 个 .md，检查 {checked} 条相对链接）",
              file=out)
        return 1
    print(f"结果：绿，无断链"
          f"（扫描 {len(md_files)} 个 .md，检查 {checked} 条相对链接）",
          file=out)
    return 0


def self_test(out=sys.stdout):
    """防假绿双向自测：好样本必须绿，坏样本必须红且报出断链行。"""
    failures = []
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "sub").mkdir()
        (root / "target.md").write_text("# 目标\n", encoding="utf-8")
        (root / "sub" / "inner.md").write_text("# 内页\n", encoding="utf-8")

        good = root / "good"
        good.mkdir()
        (good / "with space.md").write_text("# 空格\n", encoding="utf-8")
        (good / "file(1).md").write_text("# 括号\n", encoding="utf-8")
        (good / "a.md").write_text(
            "# 好样本\n"
            "[同级](../target.md) [子目录](../sub/inner.md#章节) "
            "[纯锚点](#好样本) [外链](https://example.com/x.md) "
            "[邮件](mailto:a@example.com) ![图](../target.md)\n"
            "[带标题](../target.md \"标题\") [尖括号](<with space.md>) "
            "[编码](with%20space.md) [括号路径](file(1).md) "
            "[目录](../sub) [绝对](/abs.md) [协议相对](//example.com/x.md)\n"
            "[引用式][ref]\n"
            "[ref]: ../sub/inner.md\n"
            "`[代码示例](missing-in-code.md)`\n"
            "````\n```\n[长围栏示例](missing-in-fence.md)\n````\n",
            encoding="utf-8")

        bad = root / "bad"
        bad.mkdir()
        (bad / "b.md").write_text(
            "# 坏样本\n"
            "[好的](../target.md)\n"
            "[坏的](no-such-file.md)\n"
            "[带锚点的坏的](also-missing.md#章节)\n",
            encoding="utf-8")

        print("== 自测 1：好样本应绿 ==", file=out)
        buf = io.StringIO()
        rc_good = run_check(good, out=buf)
        print(buf.getvalue(), end="", file=out)

        print("== 自测 2：坏样本应红 ==", file=out)
        buf = io.StringIO()
        rc_bad = run_check(bad, out=buf)
        bad_output = buf.getvalue()
        print(bad_output, end="", file=out)

    if rc_good != 0:
        failures.append(f"好样本未绿（退出码 {rc_good}），检查误报")
    if rc_bad != 1:
        failures.append(f"坏样本未红（退出码 {rc_bad}），检查假绿")
    for expected in ("b.md:3 -> no-such-file.md",
                     "b.md:4 -> also-missing.md#章节"):
        if expected not in bad_output:
            failures.append(f"坏样本输出缺少断链行: {expected}")
    if "target.md" in bad_output.split("结果")[0]:
        failures.append("坏样本把存在目标误报为断链")

    if failures:
        for f in failures:
            print(f"SELF-TEST FAIL: {f}", file=out)
        return 1
    print("SELF-TEST PASS: 好样本绿、坏样本红，防假绿双向成立", file=out)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Markdown 相对链接断链检查")
    ap.add_argument("directory", nargs="?", default=".",
                    help="要扫描的目录（默认当前目录）")
    ap.add_argument("--self-test", action="store_true",
                    help="运行防假绿双向自测后退出")
    args = ap.parse_args(argv)
    if args.self_test:
        return self_test()
    return run_check(args.directory)


if __name__ == "__main__":
    sys.exit(main())
