# -*- coding: utf-8 -*-
"""生成应用图标"""
from PIL import Image, ImageDraw
import os

S = 1024  # 超采样
GREEN = (7, 193, 96)
DARK = (18, 21, 27)


def rounded(draw, box, r, fill):
    draw.rounded_rectangle(box, radius=r, fill=fill)


def make():
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    # 背景圆角方块
    rounded(d, (0, 0, S - 1, S - 1), int(S * 0.225), DARK)

    # 绿色图框
    pad = int(S * 0.17)
    rounded(d, (pad, pad, S - pad, S - pad), int(S * 0.10), GREEN)

    # 内部画面 (深色, 模拟照片)
    ip = int(S * 0.255)
    inner = (ip, ip, S - ip, S - ip)
    rounded(d, inner, int(S * 0.055), DARK)

    # 太阳
    cx, cy, r = int(S * 0.34), int(S * 0.345), int(S * 0.052)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=GREEN)

    # 山
    base_y = S - ip - int(S * 0.028)
    d.polygon([(int(S * 0.275), base_y), (int(S * 0.455), int(S * 0.475)),
               (int(S * 0.615), base_y)], fill=GREEN)
    d.polygon([(int(S * 0.475), base_y), (int(S * 0.625), int(S * 0.545)),
               (int(S * 0.745), base_y)], fill=(120, 225, 170))

    # 右下角下载徽标
    br = int(S * 0.235)
    bx, by = S - int(S * 0.195), S - int(S * 0.195)
    d.ellipse((bx - br, by - br, bx + br, by + br), fill=DARK, outline=GREEN,
              width=int(S * 0.022))
    # 箭头
    w = int(S * 0.020)
    ax = bx
    d.line((ax, by - int(br * 0.52), ax, by + int(br * 0.10)), fill=GREEN, width=w)
    d.polygon([(ax - int(br * 0.34), by + int(br * 0.02)),
               (ax + int(br * 0.34), by + int(br * 0.02)),
               (ax, by + int(br * 0.46))], fill=GREEN)
    # 底线
    d.line((ax - int(br * 0.46), by + int(br * 0.62),
            ax + int(br * 0.46), by + int(br * 0.62)), fill=GREEN, width=w)

    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "build", "icon.ico")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    im.resize((256, 256), Image.LANCZOS).save(
        out, format="ICO", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
    # 顺便存个 png 预览
    im.resize((256, 256), Image.LANCZOS).save(out.replace(".ico", ".png"))
    print("icon ->", out)


if __name__ == "__main__":
    make()
