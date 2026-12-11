#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""生成 README 用的界面截图（SVG）。

为什么是 SVG 而不是 PNG：仓库由 GitHub API 托管，只能推文本文件，二进制会被编码破坏。
SVG 是纯文本，且矢量在任何缩放下都清晰。

数据全部虚构，与 docs/demo.html 保持同一套假数据。

用法：
    python docs/make_screenshot_svg.py
输出：
    docs/screenshot.svg
"""
import os

W, H = 1400, 980
FONT = "'Microsoft YaHei','PingFang SC','Hiragino Sans GB','Segoe UI',sans-serif"

C = {
    "bg": "#0e1014", "panel": "#161a20", "panel2": "#1c212a", "panel3": "#232a35",
    "line": "#272e39", "line2": "#333c4a", "text": "#e8ecf2",
    "dim": "#8992a3", "dim2": "#69717f", "accent": "#07c160", "warn": "#e0a344",
    "listbg": "#0f1319", "rowsplit": "#171c24", "grpbg": "#141922",
}

out = []
_uid = [0]


def next_id(prefix):
    _uid[0] += 1
    return f"{prefix}{_uid[0]}"


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def rect(x, y, w, h, rx=0, fill="none", stroke=None, sw=1, op=None):
    a = f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}"'
    if rx:
        a += f' rx="{rx}"'
    a += f' fill="{fill}"'
    if stroke:
        a += f' stroke="{stroke}" stroke-width="{sw}"'
    if op is not None:
        a += f' opacity="{op}"'
    out.append(a + '/>')


def text(x, y, s, size=13, color=None, weight=400, anchor="start", op=None, ls=None):
    if not s:
        return
    a = (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FONT}" '
         f'font-size="{size}" fill="{color or C["text"]}" font-weight="{weight}"')
    if anchor != "start":
        a += f' text-anchor="{anchor}"'
    if op is not None:
        a += f' opacity="{op}"'
    if ls is not None:
        a += f' letter-spacing="{ls}"'
    out.append(a + f'>{esc(s)}</text>')


def hline(x1, y, x2, color, sw=1):
    out.append(f'<line x1="{x1:.1f}" y1="{y:.1f}" x2="{x2:.1f}" y2="{y:.1f}" '
               f'stroke="{color}" stroke-width="{sw}"/>')


# ---------------------------------------------------------------- 假图
def fake_photo(idx, x, y, size):
    """模拟一张照片：渐变底 + 若干半透明圆。id 必须全局唯一，否则 clipPath 串台。"""
    hues = [(205, 32), (28, 45), (150, 28), (265, 30), (12, 40), (190, 26)]
    h1, s1 = hues[idx % len(hues)]
    h2 = (h1 + 40 + (idx * 17) % 90) % 360
    gid, cid = next_id("gp"), next_id("cp")
    out.append(f'<linearGradient id="{gid}" x1="0" y1="0" x2="1" y2="1">'
               f'<stop offset="0" stop-color="hsl({h1},{s1}%,34%)"/>'
               f'<stop offset="1" stop-color="hsl({h2},{s1 + 10}%,20%)"/></linearGradient>')
    out.append(f'<clipPath id="{cid}"><rect x="{x:.1f}" y="{y:.1f}" '
               f'width="{size}" height="{size}" rx="8"/></clipPath>')
    out.append(f'<g clip-path="url(#{cid})">')
    out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{size}" height="{size}" fill="url(#{gid})"/>')
    for i in range(2 + idx % 3):
        cx = x + (((idx * 37 + i * 53) % 100) / 100) * size
        cy = y + (((idx * 61 + i * 29) % 100) / 100) * size
        r = (18 + (idx * 13 + i * 21) % 34) / 100 * size
        hh = (h2 + i * 25) % 360
        out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" '
                   f'fill="hsl({hh},{45 + i * 8}%,{52 + i * 6}%)" opacity="0.5"/>')
    out.append('</g>')
    out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{size}" height="{size}" rx="8" '
               f'fill="none" stroke="#272e39"/>')


def tick(x, y, on):
    if on:
        rect(x, y, 20, 20, 6, C["accent"])
        out.append(f'<path d="M{x + 5:.1f} {y + 10:.1f} l3.5 3.5 l6-7" fill="none" '
                   f'stroke="#ffffff" stroke-width="2" stroke-linecap="round" '
                   f'stroke-linejoin="round"/>')
    else:
        rect(x, y, 20, 20, 6, "rgba(0,0,0,0.35)", "rgba(255,255,255,0.85)", 2, 0.75)


def magnifier(cx, cy):
    out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="4.6" fill="none" '
               f'stroke="{C["dim2"]}" stroke-width="1.5"/>')
    out.append(f'<line x1="{cx + 3.4:.1f}" y1="{cy + 3.4:.1f}" x2="{cx + 6.6:.1f}" '
               f'y2="{cy + 6.6:.1f}" stroke="{C["dim2"]}" stroke-width="1.5" '
               f'stroke-linecap="round"/>')


# ---------------------------------------------------------------- 画布
out.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
           f'viewBox="0 0 {W} {H}">')
rect(0, 0, W, H, 0, C["bg"])

# ============ 顶栏 ============
rect(0, 0, W, 60, 0, "#141821")
hline(0, 60, W, C["line"])

out.append('<linearGradient id="logoGrad" x1="0" y1="0" x2="1" y2="1">'
           '<stop offset="0" stop-color="#07c160"/><stop offset="1" stop-color="#0a8f4c"/>'
           '</linearGradient>')
rect(20, 14, 32, 32, 9, "url(#logoGrad)")
out.append('<rect x="29" y="22.5" width="14" height="12.5" rx="2.2" fill="none" '
           'stroke="#04220f" stroke-width="1.6"/>')
out.append('<circle cx="33.3" cy="26.6" r="1.5" fill="#04220f"/>')
out.append('<path d="M29.7 33.4 l4.2-4.4 l3 3.2 l2.2-2.2 l3.4 3.4" fill="none" '
           'stroke="#04220f" stroke-width="1.5" stroke-linecap="round"/>')

text(62, 27, "微信图片整理", 15, C["text"], 650)
text(62, 44, "同步完成 · 近3天", 11, C["dim2"])

SEGS = [("近3天", True), ("近7天", False), ("近1月", False), ("近3月", False), ("全部", False)]
BTN_W = [58, 58, 58, 58, 46]
seg_w = sum(BTN_W) + 2 * 4 + 4
seg_x = 1272 - seg_w
rect(seg_x, 15, seg_w, 30, 9, C["panel2"], C["line2"])
cx = seg_x + 2
for (label, on), bw in zip(SEGS, BTN_W):
    if on:
        rect(cx, 17, bw, 26, 7, "rgba(7,193,96,0.16)")
        rect(cx, 17, bw, 26, 7, "none", "rgba(7,193,96,0.35)")
        text(cx + bw / 2, 31, label, 12, "#5adaa0", 600, "middle")
    else:
        text(cx + bw / 2, 31, label, 12, C["dim"], 400, "middle")
    cx += bw + 2

rect(1294, 15, 86, 30, 9, C["panel2"], C["line2"])
text(1337, 31, "同步最新", 12.5, C["text"], 400, "middle")

# ============ 账号条 ============
rect(0, 60, W, 70, 0, C["listbg"])
hline(0, 130, W, C["line"])


def acct_card(x, w, name, meta, initial, on=False, off=False, badge=None):
    rect(x, 70, w, 50, 11, "#101c15" if on else C["panel"], C["accent"] if on else C["line"])
    rect(x + 9, 78, 34, 34, 8, "#1f4d33" if on else "#232a35")
    text(x + 26, 96, initial, 14, "#5adaa0" if on else "#8fa0b5", 600, "middle")
    tx = x + 53
    op = 0.55 if off else None
    text(tx, 90, name, 13, C["text"], 600, op=op)
    text(tx, 106, meta, 10.5, C["dim2"], 400, op=op)
    if badge:
        text(x + w - 12, 70, badge, 9.5, C["warn"], 700, "end")


acct_card(20, 152, "全部账号", "2 个账号 · 14 个会话", "全")
acct_card(186, 226, "演示微信 A", "9 个会话 · 631 图 · 18 视频", "A", on=True)
acct_card(426, 250, "演示微信 B", "未登录，需打开微信登录后同步", "B", off=True, badge="未登录")

# ============ 工具条 ============
rect(0, 130, W, 50, 0, C["panel"])
hline(0, 180, W, C["line"])

rect(20, 139, 260, 32, 9, C["panel2"], C["line2"])
magnifier(38, 155)
text(58, 155, "搜索好友 / 群名", 12.5, C["dim2"], 400, "start")

rect(292, 139, 108, 32, 9, C["panel2"], C["line2"])
text(306, 155, "全部类型", 12.5, C["text"], 400, "start")
text(384, 155, "▾", 9, C["dim2"], 400, "middle")

rect(420, 146, 13, 13, 3, C["accent"])
out.append('<path d="M422.6 152.4 l2.4 2.4 l4.4-4.8" fill="none" stroke="#04220f" '
           'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>')
text(442, 155, "仅有图片/视频", 12.5, C["dim"], 400, "start")

text(1380, 155, "共 9 个（好友 4 · 群聊 5）", 11.5, C["dim2"], 400, "end")

# ============ 左侧列表 ============
rect(0, 180, 380, H - 180, 0, C["listbg"])
hline(380, 180, 380, C["line"])

FRIENDS = [("张三", "🖼 6", "2.1 MB", "18:22"),
           ("李四", "🖼 3", "964 KB", "17:05"),
           ("产品-小林", "🖼 9  🎬 1", "4.7 MB", "15:41"),
           ("陈工", "🖼 2", "612 KB", "11:30")]
GROUPS = [("产品需求讨论群", "🖼 42  🎬 3", "28.4 MB", "18:22", True),
          ("前端技术交流", "🖼 21", "9.8 MB", "14:07", False),
          ("家庭群", "🖼 12  🎬 2", "15.2 MB", "09:55", False),
          ("周末爬山小队", "🖼 8  🎬 1", "6.3 MB", "昨天", False),
          ("公司通知群", "🖼 4", "1.2 MB", "昨天", False),
          ("设计稿评审", "🖼 17  🎬 1", "11.6 MB", "周一", False),
          ("老同学", "🖼 5", "3.2 MB", "周一", False)]


def group_header(y, label, count, mid=False):
    rect(0, y, 380, 32, 0, C["grpbg"])
    hline(0, y, 380, "#1a2029")
    if mid:
        hline(0, y, 380, C["line"])
    text(14, y + 16, label, 11.5, C["dim"], 600, "start", ls=0.3)
    rect(336, y + 8, 28, 16, 7, "#1e2530")
    text(350, y + 16, str(count), 10.5, C["dim2"], 400, "middle")


def session_row(y, name, media, size, time, icon_bg, icon_fg, icon, on=False):
    if on:
        rect(0, y, 380, 57, 0, "#12241a")
        rect(0, y, 2, 57, 0, C["accent"])
    hline(0, y + 57, 380, C["rowsplit"])
    ix = 12 if on else 14
    rect(ix, y + 12, 32, 32, 8, icon_bg)
    text(ix + 16, y + 28, icon, 14, icon_fg, 400, "middle")
    text(ix + 42, y + 24, name, 13, C["text"], 550)
    text(ix + 42, y + 41, media, 10.5, C["dim"], 400, "start")
    text(ix + 42 + 66, y + 41, size, 10.5, C["dim2"], 400, "start")
    text(366, y + 22, time, 10, C["dim2"], 400, "end")


y = 180
group_header(y, "👤 好友", 4)
y += 32
for n, m, s, t in FRIENDS:
    session_row(y, n, m, s, t, "#1b2a33", "#6fb8e0", "👤")
    y += 57

group_header(y, "👥 群聊", 7, mid=True)
y += 32
for n, m, s, t, on in GROUPS:
    session_row(y, n, m, s, t, "#2a2033", "#b98ce0", "👥", on=on)
    y += 57

# ============ 右侧详情 ============
DX = 404
rect(DX, 200, 52, 52, 12, "#2a2033")
text(DX + 26, 227, "群", 20, "#b98ce0", 400, "middle")
text(DX + 66, 219, "产品需求讨论群", 17, C["text"], 650)
rect(DX + 66 + 126, 205, 36, 17, 6, "#2a2033")
text(DX + 66 + 144, 214, "群聊", 10, "#b98ce0", 600, "middle")

text(DX + 66, 240, "42 张图", 11.5, C["dim2"])
text(DX + 66 + 54, 240, "3 个视频", 11.5, C["dim2"])
text(DX + 66 + 120, 240, "共 28.4 MB", 11.5, C["dim2"])
text(DX + 66 + 206, 240, "最后活跃 12-09 18:22", 11.5, C["dim2"])

rect(DX, 272, 972, 44, 10, C["panel2"], C["line"])
text(DX + 14, 295, "已选 3 张", 12, C["dim"], 400, "start")
rect(1264, 280, 52, 28, 9, C["panel2"], C["line2"])
text(1290, 295, "全选", 12, C["text"], 400, "middle")
rect(1324, 280, 52, 28, 9, C["panel2"], C["line2"])
text(1350, 295, "清空", 12, C["text"], 400, "middle")

GRID_X = DX
CELL = 112
GAP = 8
PER_ROW = 8


def day_section(y, label, count, seeds, sel):
    text(DX, y + 10, label, 13, C["text"], 650)
    text(DX + 78, y + 10, f"{count} 张", 11, C["dim2"])
    hline(DX + 124, y + 5, 1376, C["line"])
    gy = y + 22
    for i, seed in enumerate(seeds):
        r, c = divmod(i, PER_ROW)
        x = GRID_X + c * (CELL + GAP)
        yy = gy + r * (CELL + GAP)
        fake_photo(seed, x, yy, CELL)
        tick(x + 6, yy + 6, i in sel)
    rows = (len(seeds) + PER_ROW - 1) // PER_ROW
    return gy + rows * (CELL + GAP) - GAP


y1 = day_section(332, "2026-12-09", 16,
                 [3, 11, 7, 19, 5, 23, 2, 14, 9, 21, 6, 16, 1, 13, 8, 20], [1, 4])
y2 = day_section(y1 + 20, "2026-12-08", 14,
                 [6, 13, 8, 17, 4, 25, 1, 10, 16, 12, 22, 7, 19, 3], [])

EXP_Y = y2 + 22
rect(DX, EXP_Y, 972, 56, 12, C["panel"], C["line"])
rect(DX + 14, EXP_Y + 13, 620, 30, 9, C["panel2"], C["line2"])
text(DX + 28, EXP_Y + 28, r"D:\导出\产品需求讨论群", 12, C["dim"], 400, "start")
rect(DX + 648, EXP_Y + 13, 86, 30, 9, C["panel2"], C["line2"])
text(DX + 691, EXP_Y + 28, "选择目录", 12, C["text"], 400, "middle")
rect(DX + 744, EXP_Y + 13, 214, 30, 9, C["accent"])
text(DX + 851, EXP_Y + 28, "导出原图 + 视频", 12, "#04220f", 600, "middle")

out.append('</svg>')

dst = os.path.join(os.path.dirname(os.path.abspath(__file__)), "screenshot.svg")
with open(dst, "w", encoding="utf-8") as f:
    f.write("\n".join(out))
print(f"written: {dst}  ({os.path.getsize(dst) / 1024:.1f} KB, {H}px tall)")
