# -*- coding: utf-8 -*-
"""微信图片/视频整理器 · 本地服务 v2"""
import io
import json
import os
import sys
import threading
import time
import traceback
import urllib.parse

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core


def _res(rel):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)


WEB = _res("web")

STORE = None
DK = None
ACCOUNTS = []
SESSIONS = []
BYID = {}
STATE = {
    "phase": "idle",
    "msg": "",
    "done": 0,
    "total": 0,
    "error": "",
    "last_sync": 0,
    "videos_ready": False,
    "result": None,
    "result_dir": "",
    "days": 3,          # 当前同步窗口（0 = 全部历史）
}
THUMB_CACHE = {}
PREVIEW_CACHE = {}
CACHE_MAX = 800
SYNC_DAYS = 3           # 最近一次使用的窗口，/api/sync 不带 days 时沿用它


def log(*a):
    try:
        print("[srv]", *a, flush=True)
    except Exception:
        pass


# ---------------------------------------------------------------- 同步

def do_sync(days=None):
    global STORE, DK, ACCOUNTS, SESSIONS, BYID, SYNC_DAYS
    if days is None:
        days = SYNC_DAYS
    days = int(days)
    if days < 0:
        days = 0
    SYNC_DAYS = days
    STATE.update(phase="syncing", msg="正在同步…", done=0, total=0, error="",
                 videos_ready=False, result=None, days=days)
    try:
        store, dk, accounts, sessions = core.run_sync(
            days, progress=lambda m: STATE.update(msg=m))
        STORE, DK = store, dk
        ACCOUNTS = accounts
        SESSIONS = sessions
        BYID = {str(i): s for i, s in enumerate(SESSIONS)}
        THUMB_CACHE.clear()
        PREVIEW_CACHE.clear()
        STATE.update(phase="ready", msg="同步完成", last_sync=int(time.time()))

        def bg():
            try:
                core.fill_video_counts(dk, ACCOUNTS, SESSIONS,
                                       progress=lambda m: STATE.update(msg=m))
                STATE.update(videos_ready=True, msg="同步完成")
            except Exception:
                log("视频统计失败", traceback.format_exc())
                STATE.update(videos_ready=True)
        threading.Thread(target=bg, daemon=True).start()
    except Exception as e:
        log("同步失败", traceback.format_exc())
        STATE.update(phase="ready", error=str(e), msg="同步失败")


def session_payload(s):
    m = s["months"]
    return {
        "acct": s["acct"], "name": s["name"], "kind": s["kind"],
        "img": s["img"], "vid": s["vid"], "bytes": s["img_bytes"],
        "ts": s["ts"], "username": s["username"],
        "range": (m[0] + "~" + m[-1]) if m else "",
    }


# ---------------------------------------------------------------- 缩略图

def preview_items(s, need=0):
    """预览列表按会话缓存（整份缓存，按需切片）。

    注意：早期版本只缓存 60 张，前端一次要全部时第 61 张之后全 404，
    导致网格里大量空格子。这里统一缓存全量 + md5 索引。
    """
    key = id(s)
    hit = PREVIEW_CACHE.get(key)
    if hit is None:
        hit = core.preview_list(DK, s, limit=0) if DK else []
        idx = {x["md5"]: x for x in hit}
        if len(PREVIEW_CACHE) > 160:      # 最多缓存 80 个会话的列表 + 索引
            PREVIEW_CACHE.clear()
        PREVIEW_CACHE[key] = hit
        PREVIEW_CACHE[("idx", key)] = idx
    if need and need > 0:
        return hit[:need]
    return hit


def preview_item(s, md5):
    """按 md5 取单个预览项（O(1)，避免整表 linear scan）"""
    preview_items(s)
    return PREVIEW_CACHE.get(("idx", id(s)), {}).get(md5)


def thumb_by_md5(s, md5, size=240):
    key = (id(s), md5, size)
    if key in THUMB_CACHE:
        return THUMB_CACHE[key]
    if not (DK and STORE):
        return None
    item = preview_item(s, md5)
    if item is None:
        return None
    ki = STORE.image_key(s["acct"])
    if not ki.get("ok"):
        return None
    data, ext = STORE.decrypt_image(item["path"], ki)
    if not data or not ext:
        return None
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(data))
        im.thumbnail((size, size))
        buf = io.BytesIO()
        im.convert("RGB").save(buf, format="JPEG", quality=80)
        out = buf.getvalue()
    except Exception:
        return None
    if len(THUMB_CACHE) > CACHE_MAX:
        THUMB_CACHE.clear()
    THUMB_CACHE[key] = out
    return out


def avatar_bytes(acct, username):
    key = ("av", acct, username)
    if key in THUMB_CACHE:
        return THUMB_CACHE[key]
    if not DK:
        return None
    raw = DK.avatar(acct, username)
    if not raw:
        return None
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(raw))
        im.thumbnail((96, 96))
        buf = io.BytesIO()
        im.convert("RGB").save(buf, format="JPEG", quality=82)
        out = buf.getvalue()
        THUMB_CACHE[key] = out
        return out
    except Exception:
        return None


# ---------------------------------------------------------------- 导出

def export_job(sid, outdir, only=None):
    s = BYID.get(str(sid))
    if not s:
        STATE.update(phase="ready", error="会话不存在")
        return
    STATE.update(phase="exporting", msg="准备导出…", done=0, total=0,
                 error="", result=None)
    try:
        def prog(i, n, _k):
            STATE.update(done=i, total=n, msg=f"导出图片 {i}/{n}")
        only_md5s = set(only) if only else None
        stats = core.export_session(DK, STORE, s, outdir, progress=prog,
                                    only_md5s=only_md5s,
                                    include_video=only_md5s is None)
        STATE.update(phase="ready", msg="导出完成", done=1, total=1,
                     result=stats, result_dir=os.path.join(outdir, core.sanitize(s["name"])))
    except Exception as e:
        log("导出失败", traceback.format_exc())
        STATE.update(phase="ready", error=str(e), msg="导出失败")


# ---------------------------------------------------------------- HTTP

class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except Exception:
            pass

    def _j(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False, default=str))

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        path = u.path
        try:
            if path in ("/", "/index.html"):
                with open(os.path.join(WEB, "index.html"), "rb") as f:
                    return self._send(200, f.read(), "text/html; charset=utf-8")

            if path == "/api/state":
                d = dict(STATE)
                d["count"] = len(SESSIONS)
                d["accounts"] = ACCOUNTS
                d["store_root"] = getattr(STORE, "root", None)
                return self._j(d)

            if path == "/api/env":
                # 排查用：看清打包环境下找到的 ffmpeg 与运行路径
                return self._j({
                    "ffmpeg": core.ffmpeg_path(),
                    "frozen": getattr(sys, "frozen", False),
                    "executable": sys.executable,
                    "meipass": getattr(sys, "_MEIPASS", ""),
                    "cache_dir": core.CACHE_DIR,
                })

            if path == "/api/diag_images":
                # 排查图片密钥：输出每个账号的 code/wxid 候选与提取结果
                out = {"accounts": [], "root": getattr(STORE, "root", None)}
                st = STORE or core.Store()
                codes = st.code_candidates()
                out["codes"] = codes
                for acct in st.accounts():
                    info = {"acct": acct,
                            "wxid_cands": core.wxid_candidates(acct),
                            "code_cands": codes}
                    ki = st.image_key(acct)
                    info["ok"] = ki.get("ok")
                    info["code"] = ki.get("code")
                    # 取一个样本看文件头
                    base = os.path.join(st.root, acct, "msg", "attach")
                    sample_head = None
                    sample_name = None
                    if os.path.isdir(base):
                        for hd in os.listdir(base):
                            p = os.path.join(base, hd)
                            if not os.path.isdir(p):
                                continue
                            for root2, _, files in os.walk(p):
                                if os.path.basename(root2) != "Img":
                                    continue
                                for f in files:
                                    if f.endswith("_t.dat"):
                                        continue
                                    fp = os.path.join(root2, f)
                                    try:
                                        with open(fp, "rb") as fh:
                                            sample_head = fh.read(32)
                                        sample_name = f
                                    except OSError:
                                        continue
                                    if sample_head:
                                        break
                                if sample_head:
                                    break
                            if sample_head:
                                break
                    info["sample_name"] = sample_name
                    info["sample_head"] = sample_head.hex() if sample_head else None
                    out["accounts"].append(info)
                return self._j(out)

            if path == "/api/test_ffmpeg":
                import subprocess as sp
                out = {"ffmpeg": core.ffmpeg_path()}
                ff = out["ffmpeg"]
                if ff:
                    try:
                        r = sp.run([ff, "-hide_banner", "-version"], capture_output=True,
                                   timeout=30, creationflags=0x08000000)
                        out["ver_rc"] = r.returncode
                        out["ver_out"] = (r.stdout or b"")[:100].decode("utf-8", "ignore")
                        out["ver_err"] = (r.stderr or b"")[:200].decode("utf-8", "ignore")
                    except Exception as e:
                        out["ver_exc"] = repr(e)
                    # 拿一个真实 wxgf 样本走一次完整解码
                    try:
                        st = core.Store()
                        _accts = st.accounts() or []
                        _a = _accts[0] if _accts else ""
                        out["sample_acct"] = _a
                        ki = st.image_key(_a) if _a else None
                        base = os.path.join(st.root, _a, "msg", "attach") if _a else ""
                        sample = None
                        for root, _, files in (os.walk(base) if base else []):
                            for f in files:
                                if f.endswith(".dat") and not f.endswith("_t.dat"):
                                    d, e = st.decrypt_image(os.path.join(root, f), ki)
                                    if d and core.sniff(d) == "wxgf":
                                        sample = d
                                        break
                            if sample:
                                break
                        if sample:
                            payload = core.wxam_payload(sample)
                            out["sample_len"] = len(sample)
                            out["payload_len"] = len(payload) if payload else 0
                            if payload:
                                r2 = sp.run([ff, "-hide_banner", "-loglevel", "error",
                                             "-threads", "1", "-f", "hevc", "-i", "pipe:0",
                                             "-frames:v", "1", "-f", "image2pipe",
                                             "-vcodec", "png", "-"],
                                            input=payload, capture_output=True, timeout=90,
                                            creationflags=0x08000000)
                                out["dec_rc"] = r2.returncode
                                out["dec_out_len"] = len(r2.stdout or b"")
                                out["dec_err"] = (r2.stderr or b"")[:300].decode("utf-8", "ignore")
                        else:
                            out["sample"] = "未找到 wxgf 样本"
                    except Exception as e:
                        out["dec_exc"] = repr(e)
                return self._j(out)

            if path == "/api/sync":
                try:
                    days = int(q.get("days", [str(SYNC_DAYS)])[0])
                except ValueError:
                    days = 3
                if STATE["phase"] == "syncing":
                    return self._j({"ok": False, "msg": "正在同步"})
                threading.Thread(target=do_sync, args=(days,), daemon=True).start()
                return self._j({"ok": True, "days": days})

            if path == "/api/sessions":
                kw = (q.get("kw", [""])[0] or "").strip().lower()
                kind = q.get("kind", ["all"])[0]
                acct = q.get("acct", ["all"])[0]
                media = q.get("media", ["1"])[0] == "1"
                out = []
                for i, s in enumerate(SESSIONS):
                    if kind != "all" and s["kind"] != kind:
                        continue
                    if acct != "all" and s["acct"] != acct:
                        continue
                    if media and not (s["img"] or s["vid"]):
                        continue
                    if kw and kw not in s["name"].lower() and kw not in s["username"].lower():
                        continue
                    d = session_payload(s)
                    d["id"] = str(i)
                    out.append(d)
                total = len(out)          # 真实匹配数（不受截断影响）
                out = out[:3000]          # 一次性渲染太多会卡，先给前 3000
                return self._j({"total": total, "shown": len(out), "items": out})

            if path == "/api/thumbs":
                sid = q.get("sid", [""])[0]
                s = BYID.get(sid)
                if not s:
                    return self._j({"groups": [], "total": 0})
                n = int(q.get("n", ["0"])[0])  # 0 = 全部
                items = preview_items(s, n)
                groups = core.group_by_day(items)
                out = []
                for g in groups:
                    out.append({
                        "day": g["day"], "count": g["count"],
                        "items": [{"md5": it["md5"],
                                   "url": f"/thumb?sid={sid}&md5={it['md5']}"}
                                  for it in g["items"]],
                    })
                return self._j({"groups": out, "total": len(items)})

            if path == "/thumb":
                sid = q.get("sid", [""])[0]
                md5 = q.get("md5", [""])[0]
                s = BYID.get(sid)
                b = thumb_by_md5(s, md5) if s and md5 else None
                if not b:
                    return self._send(404, b"", "image/jpeg")
                return self._send(200, b, "image/jpeg")

            if path == "/avatar":
                acct = q.get("acct", [""])[0]
                user = q.get("u", [""])[0]
                if not user and acct and DK:
                    user = core.clean_wxid(acct)
                b = avatar_bytes(acct, user)
                if not b:
                    return self._send(404, b"", "image/jpeg")
                return self._send(200, b, "image/jpeg")

            return self._j({"error": "not found"}, 404)
        except Exception:
            log("GET 异常", traceback.format_exc())
            return self._j({"error": "internal"}, 500)

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b"{}"
        try:
            body = json.loads(raw.decode("utf-8") or "{}")
        except Exception:
            body = {}

        if u.path == "/api/export":
            if STATE["phase"] == "exporting":
                return self._j({"ok": False, "msg": "正在导出"})
            sid = str(body.get("sid"))
            outdir = body.get("outdir") or os.path.join(
                os.path.expanduser("~"), "Desktop", "微信导出")
            only = body.get("only") or None  # 勾选的 md5 列表，空=导出全部
            threading.Thread(target=export_job, args=(sid, outdir, only), daemon=True).start()
            return self._j({"ok": True, "outdir": outdir})

        if u.path == "/api/open":
            p = body.get("path") or ""
            if p and os.path.isdir(p):
                try:
                    os.startfile(p)
                except Exception:
                    pass
                return self._j({"ok": True})
            return self._j({"ok": False})

        return self._j({"error": "not found"}, 404)


def main():
    port = int(os.environ.get("PORT", "8765"))
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    print(f"listening on {port}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
