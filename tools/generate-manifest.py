#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""扫描仓库静态资源，生成 manifest.json，供 index.html 目录页读取。
忽略：.git、.github、tools、manifest.json 自身、以及 index.html。
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IGNORE_DIRS = {".git", ".github", "tools", "node_modules", "__pycache__"}
IGNORE_FILES = {"manifest.json", "index.html"}


def human_size(n):
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / 1024 / 1024:.2f} MB"


def build_tree():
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
            node["children"].append({
                "type": "file",
                "name": fn,
                "path": rel,
                "size": os.path.getsize(full),
                "sizeText": human_size(os.path.getsize(full)),
            })
    # 排序：文件夹在前，名称按字典序
    def sort(node):
        node["children"].sort(key=lambda c: (0 if c["type"] == "dir" else 1, c["name"]))
        for c in node["children"]:
            if c["type"] == "dir":
                sort(c)
    sort(root)
    return root


if __name__ == "__main__":
    tree = build_tree()
    out = os.path.join(ROOT, "manifest.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(tree, f, ensure_ascii=False, indent=2)
    print("manifest.json written:", out)
