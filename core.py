# -*- coding: utf-8 -*-
"""
微信图片/视频整理器 · 核心模块 v2

能力：
  1. 发现微信数据目录与账号，显示真实微信昵称
  2. 从 kvcomm 派生账号级图片密钥（离线，无需微信运行）
  3. 从 Weixin.exe 内存提取 SQLCipher 密钥，解密 contact/session/message 库（带缓存）
  4. 解析「最近 N 天」联系过的好友与群，全部显示真实名字
  5. 导出原图（跳过缩略图，优先高清版）与原视频
"""
from __future__ import annotations

import datetime
import glob
import hashlib
import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import threading
import time

from Crypto.Cipher import AES

# ---------------------------------------------------------------- 常量

SIG_V2 = b"\x07\x08V2\x08\x07"
SIG_V1 = b"\x07\x08V1\x08\x07"

MAGIC_MAP = [
    (b"\xff\xd8\xff", "jpg"),
    (b"\x89PNG", "png"),
    (b"GIF8", "gif"),
    (b"RIFF", "webp"),
    (b"wxgf", "wxgf"),
    (b"BM", "bmp"),
]

KNOWN_ROOTS = [
    r"D:\xwechat_files", r"C:\xwechat_files", r"E:\xwechat_files",
    r"D:\Program Files (x86)\xwechat_files",
    r"C:\Program Files (x86)\xwechat_files",
    os.path.expandvars(r"%USERPROFILE%\xwechat_files"),
    os.path.expandvars(r"%USERPROFILE%\Documents\xwechat_files"),
]

CACHE_DIR = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"),
                         "WeChatPhoto")
PLAIN_TMP = os.path.join(os.path.dirname(CACHE_DIR), "WeChatPhoto_tmp")

SYSTEM_NAMES = {
    "filehelper": "文件传输助手", "fmessage": "朋友推荐", "floatbottle": "漂流瓶",
    "weixin": "微信团队", "medianote": "语音记事本", "weibo": "腾讯微博",
    "qqmail": "QQ邮箱", "newsapp": "腾讯新闻", "brandsessionholder": "公众号",
    "notifymessage": "服务通知", "officialaccounts": "公众号", "exmail_tool": "企业邮箱",
}


def sniff(data: bytes):
    for magic, ext in MAGIC_MAP:
        if data.startswith(magic):
            return ext
    return None


# ---------------------------------------------------------------- WxAM（微信 HEVC 图片）
#
# 微信 4.x 把一部分图片存成 "wxgf"：38~600 字节的自定义头 + 标准 HEVC 裸流，
# 不是动图格式。剥掉头之后 ffmpeg 能正常解出画面。
# 带头部的文件里，前面那一段是极小的灰度 alpha 掩码层（几百字节），
# 后面那段才是彩色主图，按 VPS 起点切分后取最后一个足够大的段即可。

WXAM_VPS = b"\x00\x00\x00\x01\x40\x01"
_WXAM_DIR = os.path.join(CACHE_DIR, "wxam")
_FFMPEG_PATH = None
# 解码要起 ffmpeg 进程，限制并发，避免一次预览把 CPU 打满
_WXAM_SEM = threading.BoundedSemaphore(max(2, min(6, (os.cpu_count() or 4) // 2)))


def ffmpeg_path():
    """查找 ffmpeg，按 环境变量 > 程序目录 > 内置 > imageio > PATH 顺序"""
    global _FFMPEG_PATH
    if _FFMPEG_PATH is not None:
        return _FFMPEG_PATH or None
    cands = []
    env = os.environ.get("WECHAT_PHOTO_FFMPEG")
    if env:
        cands.append(env)
    here = os.path.dirname(os.path.abspath(
        sys.executable if getattr(sys, "frozen", False) else __file__))
    for base in (here, getattr(sys, "_MEIPASS", "")):
        if base:
            cands.append(os.path.join(base, "ffmpeg.exe"))
            cands.append(os.path.join(base, "ffmpeg"))
    try:
        import imageio_ffmpeg
        cands.append(imageio_ffmpeg.get_ffmpeg_exe())
    except Exception:
        pass
    w = shutil.which("ffmpeg")
    if w:
        cands.append(w)
    local = os.environ.get("LOCALAPPDATA") or ""
    if local:
        cands += glob.glob(os.path.join(local, "Programs", "ffmpeg", "*", "bin", "ffmpeg.exe"))
        cands.append(os.path.join(local, "Programs", "ffmpeg", "bin", "ffmpeg.exe"))
    for c in cands:
        try:
            if c and os.path.isfile(c):
                _FFMPEG_PATH = c
                return c
        except OSError:
            continue
    _FFMPEG_PATH = ""
    # 找不到时留一份探测记录，方便排查（也记录成功时的来源）
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        with open(os.path.join(CACHE_DIR, "ffmpeg_lookup.log"), "a", encoding="utf-8") as f:
            f.write("[%s] frozen=%s exe=%s meipass=%s\n" % (
                time.strftime("%Y-%m-%d %H:%M:%S"), getattr(sys, "frozen", False),
                sys.executable, getattr(sys, "_MEIPASS", "")))
            for c in cands:
                ok = "no"
                try:
                    ok = "OK" if (c and os.path.isfile(c)) else "no"
                except OSError:
                    pass
                f.write("   %-3s %s\n" % (ok, c))
            f.write("   => 未找到\n")
    except Exception:
        pass
    return None


def _wxam_split(data):
    """按 VPS 起点切出每一段 HEVC 流，返回 [(start, end)]"""
    pos, i = [], 0
    while True:
        i = data.find(WXAM_VPS, i)
        if i < 0:
            break
        pos.append(i)
        i += 1
    if not pos:
        return []
    return [(pos[k], pos[k + 1] if k + 1 < len(pos) else len(data))
            for k in range(len(pos))]


def wxam_payload(data):
    """取出主图的 HEVC 码流。

    注意：不能按「下一个 VPS 起点」截断 —— HEVC 图像数据里可能出现和
    `00 00 00 01 40 01` 一模一样的字节序列（伪起始码），一截就把画面砍了，
    ffmpeg 会报 rc=5。alpha 掩码层的特征是很小（几百字节），跳过这些小段，
    从第一个足够长的段起始位置一路取到文件末尾即可。
    """
    segs = _wxam_split(data)
    if not segs:
        return None
    for st, en in segs:
        if en - st >= 2048:
            return data[st:]
    return data[segs[-1][0]:]


def _wxam_log(msg):
    """解码失败留痕，windowed 打包下看不到 stderr，只能靠文件"""
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        with open(os.path.join(CACHE_DIR, "wxam_err.log"), "a", encoding="utf-8") as f:
            f.write("[%s] %s\n" % (time.strftime("%H:%M:%S"), msg))
    except Exception:
        pass


def _clean_env():
    """给 ffmpeg 一个只含系统目录的 PATH。

    PyInstaller 和 webview 会往 PATH 里塞一堆 _MEI 下的 runtime 目录，其中甚至包括
    `webview\\lib\\runtimes\\win-arm64\\native` —— x64 的 ffmpeg 去加载 ARM64 的 DLL
    会直接失败，表现为 rc=5、stderr 空、一张都解不出来。ffmpeg 是静态构建，
    只依赖系统 DLL，所以给最小 PATH 最稳。
    """
    env = dict(os.environ)
    root = env.get("SystemRoot") or r"C:\Windows"
    env["PATH"] = os.pathsep.join([
        os.path.join(root, "System32"),
        root,
        os.path.join(root, "System32", "Wbem"),
    ])
    for k in ("_MEIPASS", "_MEIPASS2", "_PYI_APPLICATION_HOME_DIR",
              "_PYI_PARENT_PROCESS_LEVEL"):
        env.pop(k, None)
    return env


def _wxam_decode_ffmpeg(payload):
    """兜底方案：走 ffmpeg 子进程。

    注意：360 等安全软件会拦截「PyInstaller 程序频繁拉起外部 exe」，
    表现为 rc=5(拒绝访问) 且 stderr 全空。所以只当 PyAV 不可用时才走这里。
    """
    ff = ffmpeg_path()
    if not ff:
        return None
    import tempfile
    tmpdir = None
    try:
        tmpdir = tempfile.mkdtemp(prefix="wxam_",
                                  dir=CACHE_DIR if os.path.isdir(CACHE_DIR) else None)
        src = os.path.join(tmpdir, "in.hevc")
        dst = os.path.join(tmpdir, "out.png")
        with open(src, "wb") as f:
            f.write(payload)
        cmd = [ff, "-hide_banner", "-loglevel", "error", "-threads", "1", "-y",
               "-f", "hevc", "-i", src, "-frames:v", "1", dst]
        kw = {"creationflags": 0x08000000} if os.name == "nt" else {}
        r = subprocess.run(cmd, capture_output=True, timeout=90, env=_clean_env(), **kw)
        if r.returncode != 0 or not os.path.isfile(dst):
            _wxam_log("ffmpeg rc=%s stderr=%s payload=%d" % (
                r.returncode, (r.stderr or b"")[:300], len(payload)))
            return None
        with open(dst, "rb") as f:
            return f.read()
    except Exception as e:
        _wxam_log("ffmpeg 异常: %r" % (e,))
        return None
    finally:
        if tmpdir:
            shutil.rmtree(tmpdir, ignore_errors=True)


def wxam_decode(data):
    """wxgf 字节 -> PNG 字节；失败返回 None。

    主路径用 PyAV 在进程内解码，不启动外部进程 —— 既避开安全软件拦截，
    也快得多（0.02~0.1s/张，ffmpeg 子进程要 0.43s）。
    """
    payload = wxam_payload(data)
    if not payload:
        _wxam_log("payload 为空（找不到 VPS 起始码）")
        return None
    try:
        import av
        with av.open(io.BytesIO(payload), format="hevc") as c:
            for frame in c.decode(video=0):
                img = frame.to_image()
                if img.mode not in ("RGB", "RGBA"):
                    img = img.convert("RGB")
                buf = io.BytesIO()
                img.save(buf, format="PNG")
                out = buf.getvalue()
                if out:
                    return out
                break
    except Exception as e:
        _wxam_log("PyAV 失败: %r" % (e,))
    return _wxam_decode_ffmpeg(payload)


def wxam_decode_cached(data, key=""):
    """带磁盘缓存的 wxgf 解码，避免预览和导出重复解同一张"""
    name = (key or hashlib.md5(data).hexdigest()) + ".png"
    p = os.path.join(_WXAM_DIR, name)
    try:
        if os.path.isfile(p) and os.path.getsize(p) > 0:
            with open(p, "rb") as f:
                return f.read()
    except OSError:
        pass
    png = wxam_decode(data)
    if png:
        try:
            os.makedirs(_WXAM_DIR, exist_ok=True)
            tmp = p + ".%d.tmp" % os.getpid()
            with open(tmp, "wb") as f:
                f.write(png)
            os.replace(tmp, p)
        except OSError:
            pass
    return png


def clean_wxid(d: str) -> str:
    """wxid_demo_b_1234 -> wxid_demo ; alice_4796 -> alice"""
    parts = d.split("_")
    if d.startswith("wxid_") and len(parts) >= 3:
        return "_".join(parts[:2])
    if len(parts) >= 2 and parts[-1].isdigit():
        return "_".join(parts[:-1])
    return d


def wxid_candidates(account: str):
    """生成账号目录名对应的所有可能 wxid，按可能性从高到低排列。

    微信 4.x 账号目录名规则（实测）：
      - wxid_abcd_0a1b        -> wxid_abcd（去掉 hex 后缀）
      - alice_4796            -> alice（去掉纯数字后缀）
      - 13800138000_0a1b      -> 13800138000（手机号注册账号，无昵称前缀）
    图片密钥 = MD5(code + wxid)[:16]，wxid 猜错就解不出图。
    这里把所有候选都列出来，image_key 会逐个自验证（sniff 命中图片魔数才算对）。
    """
    cands = []
    d = account or ""
    cands.append(d)
    cw = clean_wxid(d)
    if cw not in cands:
        cands.append(cw)

    parts = d.split("_")
    # 去掉末尾的 hex 后缀（如 _0a1b、_2c3d、_4e5f）
    if len(parts) >= 2 and re.fullmatch(r"[0-9a-f]{3,8}", parts[-1] or ""):
        without_hex = "_".join(parts[:-1])
        if without_hex not in cands:
            cands.append(without_hex)
        # 再去掉紧跟的纯数字段（手机号/时间戳），得纯微信号
        p2 = without_hex.split("_")
        if len(p2) >= 2 and p2[-1].isdigit():
            bare = "_".join(p2[:-1])
            if bare not in cands:
                cands.append(bare)
    # 去掉末尾的纯数字段（老格式 _4796）
    if len(parts) >= 2 and parts[-1].isdigit():
        no_num = "_".join(parts[:-1])
        if no_num not in cands:
            cands.append(no_num)

    # 只取第一个下划线之前的段（最激进的纯微信号）
    if parts and parts[0] and parts[0] not in cands:
        cands.append(parts[0])

    return cands


def fmt_size(n):
    n = float(n or 0)
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f}{u}"
        n /= 1024
    return f"{n:.1f}TB"


def sanitize(name: str) -> str:
    name = re.sub(r'[\\/:*?"<>|\r\n\t]', "_", (name or "").strip())
    name = name.strip(". ")
    return name[:60] or "未命名"


def hash_of(username: str) -> str:
    return hashlib.md5(username.encode()).hexdigest()


# ---------------------------------------------------------------- 图片解密

class Store:
    """微信数据目录 / 账号 / 图片密钥"""

    def __init__(self, root=None):
        self.root = root or self.find_root()
        self._img_keys = {}

    @staticmethod
    def find_root():
        for p in KNOWN_ROOTS:
            if p and os.path.isdir(p):
                try:
                    subs = os.listdir(p)
                except OSError:
                    continue
                if any(d not in ("all_users", "Backup") and os.path.isdir(os.path.join(p, d))
                       for d in subs):
                    return p
        for drive in "CDEFG":
            for sub in (f"{drive}:\\", f"{drive}:\\Program Files (x86)"):
                cand = os.path.join(sub, "xwechat_files")
                if os.path.isdir(cand):
                    return cand
        return None

    @property
    def apdata(self):
        return os.path.expandvars(r"%APPDATA%\Tencent\xwechat")

    def accounts(self):
        if not self.root or not os.path.isdir(self.root):
            return []
        out = []
        for d in os.listdir(self.root):
            full = os.path.join(self.root, d)
            if d in ("all_users", "Backup") or not os.path.isdir(full):
                continue
            if os.path.isdir(os.path.join(full, "db_storage")) or \
               os.path.isdir(os.path.join(full, "msg", "attach")):
                out.append(d)
        return sorted(out)

    def code_candidates(self):
        codes = set()
        pats = (r"key_(\d+)_", r"monitordata_(\d+)_", r"reportnow_(\d+)_")
        for base in (self.apdata, os.path.expandvars(r"%APPDATA%\Tencent\WeChat")):
            if not os.path.isdir(base):
                continue
            for p in glob.glob(os.path.join(base, "**", "kvcomm", "*"), recursive=True):
                for pat in pats:
                    m = re.match(pat, os.path.basename(p))
                    if m:
                        codes.add(int(m.group(1)))
        return sorted(codes)

    # ---- 账号级图片密钥 ----
    def image_key(self, account):
        if account in self._img_keys:
            return self._img_keys[account]
        base = os.path.join(self.root, account, "msg", "attach")
        samples = []
        if os.path.isdir(base):
            cands = []
            for hd in os.listdir(base):
                p = os.path.join(base, hd)
                if not os.path.isdir(p):
                    continue
                for root, _, files in os.walk(p):
                    if os.path.basename(root) != "Img":
                        continue
                    for f in files:
                        if f.endswith("_t.dat"):
                            continue
                        fp = os.path.join(root, f)
                        try:
                            sz = os.path.getsize(fp)
                        except OSError:
                            continue
                        if sz > 2000:
                            cands.append((sz, fp))
                            break
                    if len(cands) >= 4:
                        break
                if len(cands) >= 4:
                    break
            cands.sort(reverse=True)
            samples = [c[1] for c in cands[:2]]

        for fp in samples:
            try:
                with open(fp, "rb") as f:
                    head = f.read(1 + 15 + 32 + 16)
            except OSError:
                continue
            sig, aes_size, _ = struct.unpack("<6sLLx", head[:15])
            if sig != SIG_V2 or aes_size <= 0 or len(head) < 31:
                continue
            ct = head[15:31]
            for code in self.code_candidates():
                for w in wxid_candidates(account):
                    key = hashlib.md5(f"{code}{w}".encode()).hexdigest()[:16].encode()
                    try:
                        pt = AES.new(key, AES.MODE_ECB).decrypt(ct)
                    except Exception:
                        continue
                    if sniff(pt):
                        info = {"ok": True, "aes_key": key, "xor_key": code & 0xFF, "code": code}
                        self._img_keys[account] = info
                        return info
        info = {"ok": False}
        self._img_keys[account] = info
        return info

    def decrypt_image(self, path, ki):
        """返回 (bytes|None, ext|None)"""
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError:
            return None, None
        if len(data) < 20:
            return None, None

        if data[:6] == SIG_V2:
            _, aes_size, xor_size = struct.unpack("<6sLLx", data[:15])
            body = data[15:]
            aes_end = aes_size + 16
            if len(body) < aes_end:
                return None, None
            dec = AES.new(ki["aes_key"], AES.MODE_ECB).decrypt(body[:aes_size])
            if xor_size and len(body) >= aes_end + xor_size:
                mid = body[aes_end: len(body) - xor_size]
                tail = bytes(b ^ ki["xor_key"] for b in body[len(body) - xor_size:])
            else:
                mid = body[aes_end:]
                tail = b""
            out = dec + mid + tail
        elif data[:6] == SIG_V1:
            out = AES.new(b"cfcd208495d565ef", AES.MODE_ECB).decrypt(data[15:])
        else:
            out = None
            for magic, _ in MAGIC_MAP:
                k = data[0] ^ magic[0]
                cand = bytes(b ^ k for b in data)
                if sniff(cand):
                    out = cand
                    break
            if out is None:
                return None, None

        ext = sniff(out)
        if ext == "wxgf":
            # 微信用 HEVC 存的图，转成 PNG；转不了就原样交给调用方
            stem = os.path.basename(path or "")[:-4] if path else ""
            png = wxam_decode_cached(out, stem)
            if png:
                return png, "png"
        return out, ext


# ---------------------------------------------------------------- 数据库

class DbKit:
    """解密并查询微信数据库（contact / session / message）"""

    def __init__(self, store: Store):
        self.store = store
        self._keys = None
        self._contacts = {}
        self._me = {}
        os.makedirs(CACHE_DIR, exist_ok=True)
        # 清掉上次可能残留的明文临时库
        try:
            import shutil
            shutil.rmtree(PLAIN_TMP, ignore_errors=True)
        except Exception:
            pass

    # ---- 密钥 ----
    @property
    def keyfile(self):
        return os.path.join(CACHE_DIR, "dbkeys.json")

    def load_keys(self):
        if self._keys is not None:
            return self._keys
        try:
            with open(self.keyfile, "r", encoding="utf-8") as f:
                self._keys = json.load(f)
        except Exception:
            self._keys = {}
        return self._keys

    def save_keys(self):
        try:
            with open(self.keyfile, "w", encoding="utf-8") as f:
                json.dump(self._keys, f)
        except OSError:
            pass

    def _page1(self, acct, rel):
        src = os.path.join(self.store.root, acct, "db_storage", rel)
        if not os.path.exists(src):
            return None, None
        try:
            with open(src, "rb") as f:
                p1 = f.read(4096)
        except OSError:
            return None, None
        if len(p1) < 4096:
            return None, None
        return src, p1

    def ensure_keys(self, accts=None, progress=None) -> bool:
        """确保所需数据库的密钥齐备；缺则从微信进程内存提取"""
        keys = self.load_keys()
        accts = accts or self.store.accounts()
        need = {}
        for acct in accts:
            base = os.path.join(self.store.root, acct, "db_storage")
            if not os.path.isdir(base):
                continue
            for p in glob.glob(os.path.join(base, "**", "*.db"), recursive=True):
                try:
                    with open(p, "rb") as f:
                        p1 = f.read(4096)
                except OSError:
                    continue
                if len(p1) < 4096 or p1[:16] == b"SQLite format 3\x00":
                    continue
                salt = p1[:16].hex()
                if salt not in keys and salt not in need:
                    need[salt] = p1
        if not need:
            return True
        if progress:
            progress(f"需要从微信内存提取 {len(need)} 个数据库密钥…")
        try:
            import wcdb
        except ImportError:
            return False
        found = wcdb.extract_keys(list(need.items()), progress=progress)
        if found:
            keys.update(found)
            self._keys = keys
            self.save_keys()
        if progress:
            progress(f"密钥就绪 {len(found)}/{len(need)}")
        return len(found) == len(need)

    def ready(self, acct):
        """该账号是否能读到名字（contact + session 密钥齐备）"""
        keys = self.load_keys()
        for rel in ("contact/contact.db", "session/session.db"):
            src, p1 = self._page1(acct, rel)
            if p1 is None:
                return False
            if p1[:16].hex() not in keys:
                return False
        return True

    def plain(self, acct, rel, keep=True):
        """返回解密后的 sqlite 路径（带磁盘缓存），失败返回 None"""
        src, p1 = self._page1(acct, rel)
        if src is None:
            return None
        keys = self.load_keys()
        salt = p1[:16].hex()
        keyhex = keys.get(salt)
        if not keyhex:
            return None

        tag = hashlib.md5((acct + "|" + rel).encode()).hexdigest()[:16]
        cd = os.path.join(CACHE_DIR, "dbcache", acct)
        os.makedirs(cd, exist_ok=True)
        dst = os.path.join(cd, tag + ".db")
        meta = dst + ".json"
        if not keep:
            dst = os.path.join(PLAIN_TMP, tag + ".db")
            os.makedirs(PLAIN_TMP, exist_ok=True)
            meta = dst + ".json"
        try:
            st = os.stat(src)
            sig = {"size": st.st_size, "mtime": int(st.st_mtime), "key": salt}
        except OSError:
            return None
        try:
            with open(meta, "r", encoding="utf-8") as f:
                if json.load(f) == sig and os.path.exists(dst):
                    return dst
        except Exception:
            pass

        try:
            import wcdb
        except ImportError:
            return None
        if not wcdb.decrypt_db_file(src, dst, bytes.fromhex(keyhex)):
            return None
        try:
            with open(meta, "w", encoding="utf-8") as f:
                json.dump(sig, f)
        except OSError:
            pass
        return dst

    # ---- 联系人 ----
    def contacts(self, acct):
        if acct in self._contacts:
            return self._contacts[acct]
        out = {}
        p = self.plain(acct, "contact/contact.db")
        if p:
            import sqlite3
            try:
                con = sqlite3.connect(p)
                for u, remark, nick, alias in con.execute(
                        "select username, remark, nick_name, alias from contact"):
                    out[u] = {"remark": remark or "", "nick": nick or "", "alias": alias or ""}
                con.close()
            except Exception:
                pass
        self._contacts[acct] = out
        return out

    def me(self, acct):
        """本账号信息：昵称 / 微信号"""
        if acct in self._me:
            return self._me[acct]
        contacts = self.contacts(acct)
        # 从多个 wxid 候选中找到 contact 表里真实存在的本账号记录
        best = {"wxid": clean_wxid(acct), "nickname": "", "alias": ""}
        for w in wxid_candidates(acct):
            c = contacts.get(w)
            if c:
                best = {"wxid": w, "nickname": c["nick"] or c["alias"] or w,
                        "alias": c["alias"]}
                break
        if not best["nickname"]:
            best["nickname"] = best["wxid"]
        self._me[acct] = best
        return best

    def avatar(self, acct, username):
        """从 head_image 库取头像 JPEG 字节"""
        p = self.plain(acct, "head_image/head_image.db")
        if not p:
            return None
        import sqlite3
        try:
            con = sqlite3.connect(p)
            r = con.execute("select image_buffer from head_image where username=?",
                            (username,)).fetchone()
            con.close()
            if r and r[0] and bytes(r[0][:3]) == b"\xff\xd8\xff":
                return bytes(r[0])
        except Exception:
            pass
        return None

    # ---- 会话 ----
    def sessions(self, acct, since=0):
        """返回最近 since 之后活跃的会话"""
        p = self.plain(acct, "session/session.db")
        if not p:
            return []
        import sqlite3
        out = []
        try:
            con = sqlite3.connect(p)
            rows = con.execute(
                "select username, last_timestamp, sort_timestamp, unread_count, "
                "last_msg_type, summary from SessionTable").fetchall()
            con.close()
        except Exception:
            return []

        contacts = self.contacts(acct)
        for u, lt, st, unread, mtype, summary in rows:
            ts = max(lt or 0, st or 0)
            if ts < since:
                continue
            out.append(self._mk_session(acct, u, ts, unread, contacts))
        out.sort(key=lambda x: -x["ts"])
        return out

    def _mk_session(self, acct, username, ts, unread, contacts):
        u = username or ""
        if u.endswith("@chatroom"):
            kind = "group"
        elif u.startswith("gh_") or u.endswith("@openim") or u.endswith("@app"):
            kind = "official"
        elif u in SYSTEM_NAMES:
            kind = "system"
        else:
            kind = "friend"

        c = contacts.get(u) or {}
        if kind == "group":
            name = c.get("nick") or c.get("remark") or ""
        else:
            name = c.get("remark") or c.get("nick") or ""
        if not name:
            name = SYSTEM_NAMES.get(u) or c.get("alias") or u
        return {
            "acct": acct, "hash": hash_of(u), "username": u, "name": name,
            "kind": kind, "ts": ts, "unread": unread or 0,
            "alias": c.get("alias", ""),
            "img": 0, "img_bytes": 0, "vid": 0,
            "months": [], "cover": None,
        }

    # ---- 附件扫描 ----
    def scan_attach(self, s):
        """统计某会话的原图数量/体积/月份/封面"""
        base = os.path.join(self.store.root, s["acct"], "msg", "attach", s["hash"])
        if not os.path.isdir(base):
            return s
        cnt = 0
        total = 0
        months = set()
        cover = None
        best = 0
        for root, _, files in os.walk(base):
            if os.path.basename(root) != "Img":
                continue
            rel = os.path.relpath(root, base)
            month = None
            for part in rel.split(os.sep):
                if re.fullmatch(r"\d{4}-\d{2}", part):
                    month = part
            for f in files:
                if not f.endswith(".dat") or f.endswith("_t.dat"):
                    continue
                fp = os.path.join(root, f)
                try:
                    sz = os.path.getsize(fp)
                except OSError:
                    continue
                cnt += 1
                total += sz
                if month:
                    months.add(month)
                if sz > best:
                    best = sz
                    cover = fp
        s["img"] = cnt
        s["img_bytes"] = total
        s["months"] = sorted(months)
        s["cover"] = cover
        return s

    def image_files(self, s):
        """列出某个会话的导出候选：同 md5 优先 _h 高清版"""
        base = os.path.join(self.store.root, s["acct"], "msg", "attach", s["hash"])
        by_md5 = {}
        if not os.path.isdir(base):
            return by_md5
        for root, _, files in os.walk(base):
            if os.path.basename(root) != "Img":
                continue
            month = None
            for part in os.path.relpath(root, base).split(os.sep):
                if re.fullmatch(r"\d{4}-\d{2}", part):
                    month = part
            for f in files:
                if not f.endswith(".dat"):
                    continue
                stem = f[:-4]
                if stem.endswith("_t"):
                    continue
                md5key = re.sub(r"_(h|b)$", "", stem)
                prio = 2 if stem.endswith("_h") else (1 if stem.endswith("_b") else 0)
                cur = by_md5.get(md5key)
                if cur is None or prio > cur["prio"]:
                    try:
                        ts = os.path.getmtime(os.path.join(root, f))
                    except OSError:
                        ts = 0
                    by_md5[md5key] = {"path": os.path.join(root, f), "prio": prio,
                                      "month": month, "md5": md5key, "ts": ts}
        return by_md5

    # ---- 视频 ----
    def _video_index(self, acct):
        """本地视频文件索引：size -> [path]"""
        key = "_vidx_" + acct
        if hasattr(self, key):
            return getattr(self, key)
        idx = {}
        vd = os.path.join(self.store.root, acct, "msg", "video")
        if os.path.isdir(vd):
            for f in glob.glob(os.path.join(vd, "**", "*.mp4"), recursive=True):
                try:
                    sz = os.path.getsize(f)
                except OSError:
                    continue
                idx.setdefault(sz, []).append(f)
        setattr(self, key, idx)
        return idx

    def _msg_sig(self, acct):
        sig = []
        for f in sorted(glob.glob(os.path.join(self.store.root, acct,
                                               "db_storage", "message", "message_*.db"))):
            try:
                st = os.stat(f)
                sig.append([os.path.basename(f), st.st_size, int(st.st_mtime)])
            except OSError:
                pass
        return sig

    def _msg_tables(self, acct):
        """返回 [(plain_db_path, [Msg_ table names])]，明文库用后即删"""
        import sqlite3
        out = []
        for f in sorted(glob.glob(os.path.join(self.store.root, acct,
                                               "db_storage", "message", "message_*.db"))):
            rel = "message/" + os.path.basename(f)
            p = self.plain(acct, rel, keep=False)
            if not p:
                continue
            try:
                con = sqlite3.connect(p)
                tabs = [t[0] for t in con.execute(
                    "select name from sqlite_master where type='table' and name like 'Msg_%'")]
                con.close()
            except Exception:
                continue
            if tabs:
                out.append((p, tabs))
        return out

    def video_map(self, acct, progress=None):
        """hash -> [(msg_time, size, local_path)]，按大小+时间关联（结果落 JSON 缓存）"""
        key = "_vmap_" + acct
        if hasattr(self, key):
            return getattr(self, key)

        sig = self._msg_sig(acct)
        cache_json = os.path.join(CACHE_DIR, "vmap_" + acct + ".json")
        try:
            with open(cache_json, "r", encoding="utf-8") as f:
                d = json.load(f)
            if d.get("sig") == sig:
                val = {h: [tuple(x) for x in v] for h, v in d["map"].items()}
                setattr(self, key, val)
                return val
        except Exception:
            pass

        import sqlite3
        try:
            import zstandard
            dctx = zstandard.ZstdDecompressor()
        except ImportError:
            dctx = None

        def dec(b):
            if not b:
                return ""
            b = bytes(b)
            if b[:4] == b"\x28\xb5\x2f\xfd":
                if not dctx:
                    return ""
                try:
                    return dctx.decompress(b).decode("utf-8", "ignore")
                except Exception:
                    return ""
            return b.decode("utf-8", "ignore")

        idx = self._video_index(acct)
        out = {}
        if not idx:
            setattr(self, key, out)
            return out
        used = {}
        tmp_files = []
        try:
            for p, tabs in self._msg_tables(acct):
                tmp_files.append(p)
                if progress:
                    progress(f"扫描 {acct} 的消息库…")
                try:
                    con = sqlite3.connect(p)
                except Exception:
                    continue
                for t in tabs:
                    h = t[4:]
                    try:
                        rows = con.execute(
                            f'select create_time, message_content from "{t}" '
                            f'where (local_type & 4294967295)=43').fetchall()
                    except Exception:
                        continue
                    for ct, mc in rows:
                        s = dec(mc)
                        m = re.search(r'\slength="(\d+)"', s)
                        if not m:
                            continue
                        sz = int(m.group(1))
                        cands = idx.get(sz)
                        if not cands:
                            continue
                        best = None
                        bestd = None
                        for fp in cands:
                            try:
                                mt = os.path.getmtime(fp)
                            except OSError:
                                continue
                            score = (used.get(fp, 0), abs(mt - ct))
                            if bestd is None or score < bestd:
                                bestd = score
                                best = fp
                        if best is None:
                            continue
                        used[best] = used.get(best, 0) + 1
                        out.setdefault(h, []).append((ct, sz, best))
                con.close()
        finally:
            import gc
            import shutil as _sh
            for p in tmp_files:
                try:
                    _os2 = os
                    _os2.remove(p)
                    _os2.remove(p + ".json")
                except OSError:
                    pass
            gc.collect()
            _sh.rmtree(PLAIN_TMP, ignore_errors=True)

        try:
            with open(cache_json, "w", encoding="utf-8") as f:
                json.dump({"sig": sig, "map": out}, f)
        except OSError:
            pass
        setattr(self, key, out)
        return out


# ---------------------------------------------------------------- 导出

def run_sync(days=3, progress=None):
    """执行同步：返回 (store, dk, accounts, sessions)"""
    store = Store()
    dk = DbKit(store)

    def say(msg):
        if progress:
            progress(msg)

    say("检查数据库密钥…")
    dk.ensure_keys(progress=say)

    # days<=0 表示全部历史（不做时间过滤）
    since = 0 if days <= 0 else int(time.time()) - days * 86400
    accounts = []
    sessions = []
    for acct in store.accounts():
        ready = dk.ready(acct)
        if ready:
            say(f"读取 {acct} 联系人…")
            me = dk.me(acct)
            rows = dk.sessions(acct, since)
            say(f"整理 {acct} 的 {len(rows)} 个会话…")
            for s in rows:
                dk.scan_attach(s)
                sessions.append(s)
        else:
            wxid = clean_wxid(acct)
            me = {"wxid": wxid, "nickname": wxid, "alias": ""}
        accounts.append({
            "id": acct, "wxid": me["wxid"], "nickname": me["nickname"],
            "alias": me.get("alias", ""), "ready": ready,
            "sessions": 0, "images": 0, "videos": 0,
        })

    # 汇总
    amap = {a["id"]: a for a in accounts}
    for s in sessions:
        a = amap.get(s["acct"])
        if a:
            a["sessions"] += 1
            a["images"] += s["img"]

    sessions.sort(key=lambda x: (0 if (x["img"] or x["vid"]) else 1, -x["ts"]))
    return store, dk, accounts, sessions


def fill_video_counts(dk, accounts, sessions, progress=None):
    """后台补齐每个会话的视频数"""
    for a in accounts:
        if not a["ready"]:
            continue
        if progress:
            progress(f"扫描 {a['nickname']} 的视频…")
        vmap = dk.video_map(a["id"], progress=progress)
        cnt = {h: len({fp for _, _, fp in v}) for h, v in vmap.items()}
        for s in sessions:
            if s["acct"] == a["id"]:
                s["vid"] = cnt.get(s["hash"], 0)
                a["videos"] += s["vid"]


def preview_list(dk, s, limit=0):
    """会话的预览图列表：按时间倒序。limit<=0 表示返回全部。

    每项：{md5, path, month, ts, day}（day 为 YYYY-MM-DD，用于按日期分组）
    """
    files = dk.image_files(s)
    items = sorted(files.values(), key=lambda x: -(x.get("ts") or 0))
    for it in items:
        it["day"] = datetime.datetime.fromtimestamp(it.get("ts") or 0).strftime("%Y-%m-%d")
    if limit and limit > 0:
        items = items[:limit]
    return items


def group_by_day(items):
    """把预览列表按日期分组：[{'day': '2026-12-10', 'items': [...]}, ...]，日期倒序"""
    groups = {}
    for it in items:
        groups.setdefault(it.get("day") or "未知日期", []).append(it)
    out = [{"day": d, "count": len(v), "items": v}
           for d, v in sorted(groups.items(), reverse=True)]
    return out


def export_session(dk: DbKit, store: Store, s, outdir, progress=None,
                   only_md5s=None, include_video=True):
    """导出原图 + 原视频。only_md5s 非空时只导出这些图片（勾选导出）"""
    name = sanitize(s["name"])
    root = os.path.join(outdir, name)
    img_dir = os.path.join(root, "图片")
    vid_dir = os.path.join(root, "视频")

    ki = store.image_key(s["acct"])
    stats = {"images": 0, "img_fail": 0, "wxam": 0, "videos": 0,
             "vbytes": 0, "dedupe": 0, "bytes": 0, "errors": []}

    files = dk.image_files(s)
    if only_md5s is not None:
        files = {k: v for k, v in files.items() if k in only_md5s}
    items = sorted(files.items())
    seen = set()

    def _load(item):
        """解密（wxgf 还要解 HEVC）。并发跑在这，写盘和去重留在主线程。"""
        md5key, it = item
        if not ki.get("ok"):
            return md5key, it, None, None
        try:
            data, ext = store.decrypt_image(it["path"], ki)
        except Exception:
            return md5key, it, None, None
        return md5key, it, data, ext

    workers = max(2, min(6, (os.cpu_count() or 4) // 2))
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for i, (md5key, it, data, ext) in enumerate(ex.map(_load, items)):
            if progress:
                progress(i + 1, len(items), md5key)
            if data is None:
                stats["img_fail"] += 1
                continue
            h = hashlib.md5(data).hexdigest()
            if h in seen:
                stats["dedupe"] += 1
                continue
            seen.add(h)
            if ext == "wxgf":
                # 兜底：没 ffmpeg 或解码失败时原样保留，至少不丢数据
                sub = os.path.join(img_dir, "_未解码wxam")
                os.makedirs(sub, exist_ok=True)
                with open(os.path.join(sub, md5key + ".wxgf"), "wb") as f:
                    f.write(data)
                stats["wxam"] += 1
                continue
            # 按天归档（比月份更细，便于按日期浏览）
            ts = it.get("ts") or 0
            day = datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d") if ts else "unknown"
            sub = os.path.join(img_dir, day)
            os.makedirs(sub, exist_ok=True)
            try:
                stamp = datetime.datetime.fromtimestamp(ts).strftime("%Y%m%d_%H%M%S") if ts else "00000000_000000"
            except OSError:
                stamp = "00000000_000000"
            fn = f"{stamp}_{md5key[:8]}.{ext}"
            with open(os.path.join(sub, fn), "wb") as f:
                f.write(data)
            stats["images"] += 1
            stats["bytes"] += len(data)

    # 视频（勾选导出图片时不带视频）
    if include_video:
        vmap = dk.video_map(s["acct"])
        vids = vmap.get(s["hash"], [])
        seenv = set()
        for ct, sz, fp in vids:
            if fp in seenv:
                continue
            seenv.add(fp)
            month = datetime.datetime.fromtimestamp(ct).strftime("%Y-%m")
            sub = os.path.join(vid_dir, month)
            os.makedirs(sub, exist_ok=True)
            try:
                base = os.path.splitext(os.path.basename(fp))[0]
                stamp = datetime.datetime.fromtimestamp(ct).strftime("%Y%m%d_%H%M%S")
                dst = os.path.join(sub, f"{stamp}_{base[:8]}.mp4")
                if not os.path.exists(dst):
                    import shutil
                    shutil.copy2(fp, dst)
                stats["videos"] += 1
                stats["vbytes"] += sz
            except Exception as e:
                stats["errors"].append(str(e))
    return stats
