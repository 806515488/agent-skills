#!/usr/bin/env python3
"""Preview or initialize a project knowledge workspace. Python 3.9+, stdlib only."""

import argparse
import os
import subprocess
import sys
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / "assets"
INDEX = Path("knowledge/README.md")
ENTRY = Path("AGENTS.md")
RULES = Path("knowledge/维护与变更.md")
INDEX_MARK = b"<!-- fde-workspace:index-v2 -->"
ENTRY_MARK = b"<!-- fde-workspace:entry-v2 -->"
OLD_INDEX = b"<!-- fde-workspace:index-v1 -->"
OLD_ENTRY = b"<!-- fde-workspace:entry-v1 -->"


def safe_target(root, relative):
    dest = root / relative
    for node in (dest, *dest.parents):
        if node == root:
            break
        if node.is_symlink():
            raise ValueError(f"目标路径含符号链接，请先核对位置：{node}")
        if node.exists() and not (node.is_file() if node == dest else node.is_dir()):
            raise ValueError(f"路径类型不符：{node}")
    return dest


def plan(root):
    # Only seed the index and instructions, even with stale files in the skill folder.
    files = {name: (ASSETS / name).read_bytes() for name in (INDEX, RULES)}
    snippet = (ASSETS / "entry.md").read_bytes()
    if (not files[INDEX].startswith(INDEX_MARK) or not snippet.startswith(ENTRY_MARK)
            or not files[RULES].strip()):
        raise ValueError("技能模板不完整")
    index = safe_target(root, INDEX)
    entry = safe_target(root, ENTRY)
    if entry.exists() and entry.stat().st_nlink != 1:
        raise ValueError("AGENTS.md 有多个硬链接，请核对后手动接入。")
    old = entry.read_bytes() if entry.exists() else b""
    old.decode("utf-8")
    if index.parent.exists() and any(index.parent.iterdir()):
        if not index.is_file() or not index.read_bytes().startswith((INDEX_MARK, OLD_INDEX)):
            raise ValueError("检测到既有 knowledge 目录，保留原样。请沿用现有索引，按需手动补齐缺项。")
    has_entry = ENTRY_MARK in old or OLD_ENTRY in old
    if not has_entry and b"knowledge/README.md" in old:
        raise ValueError("AGENTS.md 已有自定义知识库入口，请沿用并核对现有规则。")
    additions = {}
    for name, content in files.items():
        if not safe_target(root, name).exists():
            additions[name] = content
    if not has_entry:
        separator = b"" if not old else b"\n" if old.endswith(b"\n") else b"\n\n"
        extra = separator + snippet
        if b"\r\n" in old:
            extra = extra.replace(b"\n", b"\r\n")
        additions[ENTRY] = extra
    return old, additions


def git_visible(root, names):
    visible = []
    for name in names:
        # A nested knowledge directory can be its own repository or worktree.
        folder = (root / name).parent
        while not folder.exists():
            folder = folder.parent
        if not any(os.path.lexists(p / ".git") for p in (folder, *folder.parents)):
            continue
        local_name = (root / name).relative_to(folder)
        check = subprocess.run(["git", "-C", str(folder), "check-ignore", "-q", "--", str(local_name)])
        if check.returncode == 1:
            visible.append(name)
        elif check.returncode != 0:
            raise ValueError("无法核实 Git 可见范围，未写入")
    return visible


def initialize(root, apply, shared):
    root = root.expanduser().resolve(strict=True)
    if not root.is_dir() or root == Path.home() or root.parent == root:
        raise ValueError("请指定具体的项目工作区目录")
    print(f"工作区 {root}")
    old, additions = plan(root)
    if OLD_ENTRY in old or ((root / INDEX).is_file() and (root / INDEX).read_bytes().startswith(OLD_INDEX)):
        print("发现旧版入口或索引。原有文档和归档约定均保留，不自动重写或补建专题页。")
    if not additions:
        print("已接入，没有需要写入的文件。")
        return 0
    for name in additions:
        print("追加" if name == ENTRY and (root / name).exists() else "新建", name)
    visible = git_visible(root, additions)
    if visible:
        print("可进入 Git 的文件", ", ".join(map(str, visible)))
        if not shared:
            print("未写入。可选用独立的个人工作区，或在明确同意团队共享后加 --shared。")
            return 2 if apply else 0
    if not apply:
        print("仅预览。使用 --apply 执行。")
        return 0
    if (old, additions) != plan(root) or visible != git_visible(root, additions):
        raise ValueError("预览后目录内容有变化，请重新核对")
    created = []
    try:
        for name, data in additions.items():
            dest = safe_target(root, name)
            if name == ENTRY and dest.exists():
                with dest.open("r+b") as stream:
                    if stream.read() != old:
                        raise ValueError("AGENTS.md 有并行变化，已停止追加")
                    stream.seek(0, os.SEEK_END)
                    stream.write(data)
            else:
                dest.parent.mkdir(parents=True, exist_ok=True)
                with dest.open("xb") as stream:
                    created.append(name)
                    stream.write(data)
            expected = old + data if name == ENTRY else data
            if dest.read_bytes() != expected:
                raise ValueError(f"写入后核对失败，请检查 {name}")
    except (OSError, ValueError):
        if created:
            print("已新建，保留待检查", ", ".join(map(str, created)), file=sys.stderr)
        raise
    print("已接入，请从 AGENTS.md 进入 knowledge/README.md。")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="已存在的目标工作区")
    parser.add_argument("--apply", action="store_true", help="写入预览所列内容")
    parser.add_argument("--shared", action="store_true", help="允许初始化 Git 可见文件，不提交")
    args = parser.parse_args()
    os.umask(0o077)
    try:
        return initialize(args.root, args.apply, args.shared)
    except (OSError, ValueError) as exc:
        print(f"未完成初始化。{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
