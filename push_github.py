#!/usr/bin/env python3
"""
S4-E2E-026 · 用 GitHub Token 建立公開倉庫並推送程式碼。

用法：
    export GH_TOKEN=ghp_xxxxxxxxxxxxxxxxxxxx
    python3 push_github.py

或者：
    GH_TOKEN=ghp_xxx REPO_NAME=my-name/S4-E2E-026-e2e-loop4 python3 push_github.py

Token 需要 `public_repo` scope（建立公開倉庫 + 推送檔案）。
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

SRC = os.path.dirname(os.path.abspath(__file__))
API = "https://api.github.com"

TOKEN = os.environ.get("GH_TOKEN", "").strip()
REPO_NAME = os.environ.get("REPO_NAME", "S4-E2E-026-e2e-loop4").strip()
DESCRIPTION = (
    "S4-E2E-026 会员空间平台 · 闭环四：小程序行为回流后的会员画像与月活核对 — "
    "端到端联调与回归测试切片（seed.py --scenario loop4 / pytest + httpx / Playwright 卡片截图）"
)


def api(method: str, path: str, data=None):
    req = urllib.request.Request(
        API + path,
        method=method,
        headers={
            "Authorization": "Bearer " + TOKEN,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
        },
        data=json.dumps(data).encode() if data is not None else None,
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read().decode()
            return r.status, (json.loads(body) if body else {})
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        try:
            return e.code, json.loads(body)
        except Exception:
            return e.code, {"message": body[:300]}


def main() -> int:
    if not TOKEN:
        print("❌ 請先設定 GH_TOKEN（ghp_ 開頭，需 public_repo scope）")
        print("   生成：https://github.com/settings/tokens → Fine-grained token → public_repo")
        return 1

    # 1) 建立公開倉庫
    st, res = api("POST", "/user/repos", {
        "name": REPO_NAME,
        "private": False,
        "description": DESCRIPTION,
        "auto_init": False,
        "has_issues": True,
    })
    if st == 201:
        print(f"✅ 已建立公開倉庫：{res['html_url']}")
    elif st == 422:
        print(f"ℹ️ 倉庫已存在：{REPO_NAME}")
    else:
        print(f"❌ 建立失敗 ({st})：{res.get('message')}")
        return 1

    st, me = api("GET", "/user")
    owner = me.get("login", "")
    st, repo = api("GET", f"/repos/{owner}/{REPO_NAME}")
    branch = repo.get("default_branch", "main")

    # 2) 收集檔案
    files = []
    for root, dirs, names in os.walk(SRC):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", ".git", ".venv", "_raw")]
        for n in names:
            if n.endswith(".pyc") or n == ".env":
                continue
            p = os.path.join(root, n)
            rel = os.path.relpath(p, SRC)
            with open(p, "rb") as f:
                content = f.read()
            files.append({
                "path": rel.replace(os.sep, "/"),
                "mode": "100755" if os.access(p, os.X_OK) else "100644",
                "type": "blob",
                "content": base64.b64encode(content).decode(),
            })
    print(f"ℹ️ 準備上傳 {len(files)} 個檔案")

    # 3) 建立 tree
    st, res = api("PUT", f"/repos/{owner}/{REPO_NAME}/git/trees/{branch}",
                  {"tree": files, "truncation": "truncation"})
    if st not in (200, 201):
        print(f"❌ tree 建立失敗 ({st})：{str(res)[:300]}")
        return 1
    tree_sha = res["sha"]

    # 4) commit（有 base 就帶 parent，冇就做 initial commit）
    st, ref = api("GET", f"/repos/{owner}/{REPO_NAME}/git/ref/heads/{branch}")
    parents = [ref["object"]["sha"]] if st == 200 else []
    st, res = api("POST", f"/repos/{owner}/{REPO_NAME}/git/commits", {
        "message": "S4-E2E-026: 小程序行为回流 → 会员画像 / 月活核对 端到端联调切片\n\n"
                   "- seed.py --scenario loop4 构造两类企业：互动企业(认证1/需求1/报名2含签到1/提问3含转人工1) 与只浏览企业\n"
                   "- 三个接口：企业详情页「小程序互动」卡片、会员画像、驾驶舱月活跃会员企业占比\n"
                   "- 有效互动 = 认证/发布/报名/签到/提问 且 source=mini；纯浏览不计入\n"
                   "- pytest + httpx 端到端用例 + Playwright 卡片截图\n"
                   "- PostgreSQL 16 + pgvector + Redis（docker-compose）与 Alembic 迁移\n",
        "tree": tree_sha,
        "parents": parents,
    })
    if st not in (200, 201):
        print(f"❌ commit 失敗 ({st})：{str(res)[:300]}")
        return 1
    commit_sha = res["sha"]

    # 5) 更新 ref
    st, res = api("PATCH", f"/repos/{owner}/{REPO_NAME}/git/refs/heads/{branch}",
                  {"sha": commit_sha, "force": True})
    if st not in (200, 201):
        print(f"❌ ref 更新失敗 ({st})：{str(res)[:300]}")
        return 1

    url = f"https://github.com/{owner}/{REPO_NAME}"
    print(f"✅ 推送完成：{url}")
    print(f"✅ commit：{commit_sha}")
    with open(os.path.join(SRC, "GITHUB_INFO.txt"), "w", encoding="utf-8") as f:
        f.write(f"repo={url}\ncommit={commit_sha}\n")
    print(f"✅ 資訊已寫入 {SRC}/GITHUB_INFO.txt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
