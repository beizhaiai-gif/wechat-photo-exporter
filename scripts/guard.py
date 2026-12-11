#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""提交前隐私体检。

这个项目要读用户本机的微信数据，最大的风险不是写错代码，
而是有人不小心把真实数据、密钥、账号名提交进仓库。

用法：
    python scripts/guard.py            # 检查 git 已暂存的文件
    python scripts/guard.py --all      # 检查工作区所有文件
    python scripts/guard.py --strict   # 警告也算失败

退出码：0 通过，1 发现问题。
"""
import os
import re
import subprocess
import sys

# ---------------------------------------------------------------- 规则

# 绝对不能出现在仓库里的文件名 / 目录
FORBIDDEN_NAMES = {
    "dbkeys.json",
    ".env",
}
FORBIDDEN_DIRS = {
    "dbcache", "build", "dist", "installer", "__pycache__",
    "WeChatPhoto_tmp", "导出", "图片", "视频", ".venv", "venv",
}
FORBIDDEN_EXT = {
    ".db", ".db-wal", ".db-shm", ".sqlite", ".dat",
    ".exe", ".msi", ".zip", ".pyc",
}

# 出站网络请求：只允许本地回环
NET_PATTERNS = [
    (re.compile(r"""\brequests\.(get|post|put|delete|head|patch|Session)\s*\("""), "requests 出站请求"),
    (re.compile(r"""\bhttpx\.(get|post|Client)\s*\("""), "httpx 出站请求"),
    (re.compile(r"""\burllib\.request\.urlopen\s*\("""), "urlopen 出站请求"),
    (re.compile(r"""\bsocket\.create_connection\s*\("""), "裸 socket 连接"),
    (re.compile(r"""\baiohttp\b"""), "aiohttp"),
]
LOOPBACK_OK = re.compile(r"""127\.0\.0\.1|localhost|::1""")

# 疑似真实账号：wxid 本体、11 位手机号、群 id
SECRET_PATTERNS = [
    (re.compile(r"""\bwxid_[a-z0-9]{6,}\b"""), "疑似真实 wxid"),
    (re.compile(r"""\b\d{11}\b"""), "疑似手机号"),
    (re.compile(r"""\b\d{6,}@chatroom\b"""), "疑似群 id"),
]

# 允许出现的示例值与代码标识符（不是真实账号）
ALLOWLIST = {
    "wxid_demo", "wxid_abcd", "wxid_abcd1234", "wxid_ab12",
    "13800138000", "13900139000",
    # 本项目自己的函数名，不是 wxid
    "wxid_candidates", "wxid_hash",
}

# 本文件自己写满了要检测的关键字，扫自己不产生意义
SELF_FILE = os.path.basename(__file__)

TEXT_EXT = {".py", ".html", ".md", ".txt", ".iss", ".bat", ".json",
            ".yml", ".yaml", ".spec", ".cmd"}
CODE_EXT = {".py", ".html", ".js", ".ts"}
MAX_SIZE = 5 * 1024 * 1024  # 5MB


def git_files(staged_only=True):
    try:
        if staged_only:
            cmd = ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"]
        else:
            cmd = ["git", "ls-files", "-co", "--exclude-standard"]
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if out.returncode != 0:
            return None
        return [f.strip() for f in out.stdout.splitlines() if f.strip()]
    except (OSError, subprocess.SubprocessError):
        return None


def walk_all():
    out = []
    for root, dirs, files in os.walk("."):
        dirs[:] = [d for d in dirs if d not in FORBIDDEN_DIRS and not d.startswith(".git")]
        for f in files:
            out.append(os.path.relpath(os.path.join(root, f), "."))
    return out


def check():
    problems, warnings = [], []

    files = git_files(staged_only=True)
    if not files:
        # CI 里没有暂存区，退回到「已跟踪 + 未忽略」的全部文件
        files = git_files(staged_only=False)
    if not files:
        print("[guard] 不是 git 仓库或 git 不可用，改为扫描工作区")
        files = walk_all()
    if not files:
        print("[guard] 没有待检查的文件")
        return 0
    print(f"[guard] 待检查 {len(files)} 个文件")

    for path in files:
        name = os.path.basename(path)
        ext = os.path.splitext(name)[1].lower()
        parts = set(path.replace("\\", "/").split("/"))

        if name in FORBIDDEN_NAMES:
            problems.append(f"{path}: 禁止提交的文件（含密钥/环境变量）")
            continue
        if parts & FORBIDDEN_DIRS:
            problems.append(f"{path}: 位于禁止提交的目录")
            continue
        if ext in FORBIDDEN_EXT:
            problems.append(f"{path}: 禁止提交的二进制/产物类型 {ext}")
            continue

        try:
            size = os.path.getsize(path)
        except OSError:
            continue
        if size > MAX_SIZE:
            problems.append(f"{path}: 文件过大 {size/1048576:.1f}MB（可能夹带数据）")

        if ext not in TEXT_EXT:
            continue
        try:
            text = open(path, encoding="utf-8", errors="ignore").read()
        except OSError:
            continue

        # 出站请求只可能写在可执行代码里；配置文件（如 CI 的检测规则）会误报
        is_code = ext in CODE_EXT
        hold = name == SELF_FILE

        for lineno, line in enumerate(text.splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith("#") or stripped.startswith("//"):
                continue

            if is_code and not hold:
                for pat, desc in NET_PATTERNS:
                    if pat.search(line) and not LOOPBACK_OK.search(line):
                        warnings.append(f"{path}:{lineno}: {desc} —— 确认不是外发数据")

            for pat, desc in SECRET_PATTERNS:
                for m in pat.findall(line):
                    if m in ALLOWLIST or any(a in m for a in ALLOWLIST):
                        continue
                    warnings.append(f"{path}:{lineno}: {desc} `{m}`")

    if problems:
        print("\n[guard] ❌ 阻断项：\n")
        for p in problems:
            print("  -", p)
    if warnings:
        print("\n[guard] ⚠️  需人工确认：\n")
        for w in warnings:
            print("  -", w)
    if not problems and not warnings:
        print(f"[guard] ✅ 检查 {len(files)} 个文件，未发现问题")
        return 0
    if problems or "--strict" in sys.argv:
        return 1
    print(f"\n[guard] 阻断 {len(problems)} 项，警告 {len(warnings)} 项")
    return 0


if __name__ == "__main__":
    sys.exit(check())
