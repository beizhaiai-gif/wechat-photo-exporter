# -*- coding: utf-8 -*-
"""微信图片/视频整理器 · 桌面客户端入口"""
import os
import socket
import sys
import threading
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import server as S


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def show_error(msg):
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, msg, "微信图片整理", 0x10)
    except Exception:
        print(msg)


_WINDOW = None


class Api:
    """暴露给前端的原生能力（注意：不要在实例上挂 window，pywebview 会递归序列化）"""

    def pick_folder(self):
        try:
            import webview
            if _WINDOW is None:
                return None
            r = _WINDOW.create_file_dialog(webview.FOLDER_DIALOG)
            if r:
                return r[0] if isinstance(r, (list, tuple)) else r
        except Exception:
            pass
        return None

    def open_folder(self, path):
        try:
            if path and os.path.isdir(path):
                os.startfile(path)
                return True
        except Exception:
            pass
        return False

    def default_dir(self):
        return os.path.join(os.path.expanduser("~"), "Desktop", "微信导出")


def main():
    # 默认随机端口；设置 WXPHOTO_PORT 可固定，方便排查问题
    try:
        port = int(os.environ.get("WXPHOTO_PORT") or 0) or free_port()
    except ValueError:
        port = free_port()
    try:
        httpd = S.ThreadingHTTPServer(("127.0.0.1", port), S.H)
    except Exception:
        show_error("本地服务启动失败:\n\n" + traceback.format_exc())
        return
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    url = f"http://127.0.0.1:{port}/"
    api = Api()
    try:
        import webview
        global _WINDOW
        win = webview.create_window(
            "微信图片整理 · 原图与视频导出",
            url,
            width=1280, height=880,
            min_size=(1000, 660),
            background_color="#0e1014",
            text_select=True,
            js_api=api,
        )
        _WINDOW = win
        webview.start(debug=False)
    except Exception:
        import webbrowser
        show_error("原生窗口启动失败，已改用浏览器打开。\n\n" + traceback.format_exc())
        webbrowser.open(url)
        threading.Event().wait()
    finally:
        try:
            httpd.shutdown()
        except Exception:
            pass


if __name__ == "__main__":
    main()
