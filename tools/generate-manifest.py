#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""扫描仓库静态资源，生成 manifest.json，供 index.html 目录页读取。

忽略：.git、.github、tools、manifest.json 自身、以及 index.html。

时间字段说明：
- updated / updatedIso：该文件在上游仓库（默认 Pawdroid/Free-servers）里最后一次
  更新的时间，换算为北京时间。本仓库只是同步上游，所以这才是用户关心的“更新时间”。
- synced / syncedIso：本仓库最后一次同步该文件的时间（本地提交时间）。
- 上游 ref 不存在时，依次退回本地提交时间、文件 mtime。
"""
import json
import os
import subprocess
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IGNORE_DIRS = {".git", ".github", "tools", "node_modules", "__pycache__"}
IGNORE_FILES = {"manifest.json", "index.html"}
CST = timezone(timedelta(hours=8))
UPSTREAM_REPO = os.environ.get("UPSTREAM_REPO", "Pawdroid/Free-servers")
UPSTREAM_REF = os.environ.get("UPSTREAM_REF", "upstream/main")


def human_size(n):
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / 1024 / 1024:.2f} MB"


def git_iso(rel, ref=None):
    """某个文件最后一次提交时间（ISO 带时区）。ref 为空表示本地 HEAD。"""
    cmd = ["git", "-C", ROOT, "log", "-1", "--format=%cI"]
    if ref:
        cmd.append(ref)
    if rel:
        cmd += ["--", rel]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        s = out.stdout.strip()
        return s or None
    except Exception:
        return None


def has_ref(ref):
    try:
        out = subprocess.run(
            ["git", "-C", ROOT, "rev-parse", "--verify", "--quiet", ref],
            capture_output=True, text=True, timeout=15,
        )
        return out.returncode == 0
    except Exception:
        return False


def human_time(iso, fallback_path=None):
    dt = None
    if iso:
        try:
            dt = datetime.fromisoformat(iso)
        except ValueError:
            dt = None
    if dt is None and fallback_path:
        try:
            dt = datetime.fromtimestamp(os.path.getmtime(fallback_path), CST)
        except OSError:
            dt = None
    if dt is None:
        return None, None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    local = dt.astimezone(CST)
    return local.strftime("%Y-%m-%d %H:%M"), local.isoformat()


def build_tree(upstream_ok):
    root = {"type": "dir", "name": "", "path": "/", "children": []}
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in IGNORE_DIRS]
        rel_dir = os.path.relpath(dirpath, ROOT)
        if rel_dir == ".":
            node = root
        else:
            node = root
            for seg in rel_dir.split(os.sep):
                match = next((c for c in node["children"] if c["type"] == "dir" and c["name"] == seg), None)
                if not match:
                    match = {"type": "dir", "name": seg, "path": rel_dir.replace(os.sep, "/"), "children": []}
                    node["children"].append(match)
                node = match
        for fn in sorted(filenames):
            if fn in IGNORE_FILES:
                continue
            full = os.path.join(dirpath, fn)
            rel = os.path.relpath(full, ROOT).replace(os.sep, "/")
            synced_iso = git_iso(rel)
            src_iso = git_iso(rel, UPSTREAM_REF) if upstream_ok else None
            text, iso = human_time(src_iso or synced_iso, full)
            sync_text, sync_iso = human_time(synced_iso, full)
            node["children"].append({
                "type": "file",
                "name": fn,
                "path": rel,
                "size": os.path.getsize(full),
                "sizeText": human_size(os.path.getsize(full)),
                "updated": text,
                "updatedIso": iso,
                "synced": sync_text,
                "syncedIso": sync_iso,
            })

    def sort(node):
        node["children"].sort(key=lambda c: (0 if c["type"] == "dir" else 1, c["name"]))
        for c in node["children"]:
            if c["type"] == "dir":
                sort(c)
    sort(root)
    return root


def fill_dir_time(node):
    """文件夹时间取子项里最新的那个。"""
    latest = None
    for c in node.get("children", []):
        if c["type"] == "dir":
            fill_dir_time(c)
        if c.get("updatedIso") and (latest is None or c["updatedIso"] > latest["updatedIso"]):
            latest = c
    if node["type"] == "dir":
        node["updated"] = latest["updated"] if latest else None
        node["updatedIso"] = latest["updatedIso"] if latest else None


if __name__ == "__main__":
    upstream_ok = has_ref(UPSTREAM_REF)
    tree = build_tree(upstream_ok)
    fill_dir_time(tree)
    head_text, head_iso = human_time(git_iso("", UPSTREAM_REF) if upstream_ok else None)
    tree["upstream"] = {
        "repo": UPSTREAM_REPO,
        "updated": head_text,
        "updatedIso": head_iso,
        "matched": upstream_ok,
    }
    out = os.path.join(ROOT, "manifest.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(tree, f, ensure_ascii=False, indent=2)
    print("manifest.json written:", out, "| upstream ref:", "ok" if upstream_ok else "missing")
