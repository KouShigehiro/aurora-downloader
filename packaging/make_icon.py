"""生成 Aurora Downloader 应用图标：深色圆角方砖 + 极光光带（品牌蓝渐变）.

输出:
    assets/aurora.png   1024px 预览
    assets/aurora.ico   多尺寸图标（16 - 256）
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
SIZE = 1024

# 品牌色（与 qml/theme/Tokens.qml / 标题栏渐变一致）
ACCENT_LIGHT = (89, 167, 255)   # #59A7FF
ACCENT = (10, 132, 255)         # #0A84FF
VIOLET = (191, 90, 242)         # #BF5AF2
TILE_TOP = (21, 23, 30)         # #15171E
TILE_BOT = (10, 10, 13)         # #0A0A0D


def lerp(a, b, t: float):
    t = max(0.0, min(1.0, t))
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(len(a)))


def cubic_bezier(p0, p1, p2, p3, n: int = 260):
    pts = []
    for i in range(n + 1):
        t = i / n
        mt = 1 - t
        x = (mt ** 3) * p0[0] + 3 * (mt ** 2) * t * p1[0] + 3 * mt * (t ** 2) * p2[0] + (t ** 3) * p3[0]
        y = (mt ** 3) * p0[1] + 3 * (mt ** 2) * t * p1[1] + 3 * mt * (t ** 2) * p2[1] + (t ** 3) * p3[1]
        pts.append((x, y))
    return pts


def core_color(t: float):
    """尾部紫 → 深蓝 → 头部浅蓝."""
    if t < 0.22:
        return lerp(VIOLET, ACCENT, t / 0.22 * 0.9)
    u = (t - 0.22) / 0.78
    return lerp(ACCENT, ACCENT_LIGHT, u)


def draw_ribbon(layer: Image.Image, pts, width_fn, color_fn, alpha: int, disc: bool = True):
    draw = ImageDraw.Draw(layer)
    n = len(pts) - 1
    for i in range(n):
        t = i / n
        w = max(1.0, width_fn(t))
        rgba = color_fn(t) + (alpha,)
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        draw.line([x0, y0, x1, y1], fill=rgba, width=round(w))
        if disc:  # 关节圆盘消除折角
            r = w / 2
            draw.ellipse([min(x0, x1) - r, min(y0, y1) - r, max(x0, x1) + r, max(y0, y1) + r], fill=rgba)


def vertical_gradient(size: int, top, bot) -> Image.Image:
    img = Image.new("RGBA", (size, size))
    px = img.load()
    for y in range(size):
        c = lerp(top, bot, y / (size - 1))
        for x in range(size):
            px[x, y] = c + (255,)
    return img


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)

    # 1) 底色圆角砖（垂直渐变）
    tile = vertical_gradient(SIZE, TILE_TOP, TILE_BOT)

    # 2) 极光主曲线（左下 → 右上 S 形）
    pts = cubic_bezier((250, 812), (690, 726), (330, 366), (792, 226))
    core_w = lambda t: 58.0 - 22.0 * t            # 尾粗头细
    glow_w = lambda t: core_w(t) * 3.4
    mid_w = lambda t: core_w(t) * 1.9

    glow = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    draw_ribbon(glow, pts, glow_w, lambda t: core_color(t), 46)
    glow = glow.filter(ImageFilter.GaussianBlur(64))

    mid = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    draw_ribbon(mid, pts, mid_w, lambda t: core_color(t), 84)
    mid = mid.filter(ImageFilter.GaussianBlur(30))

    core = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    draw_ribbon(core, pts, core_w, lambda t: core_color(t), 255)
    core = core.filter(ImageFilter.GaussianBlur(5))

    # 中心环境光晕
    halo = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    hd = ImageDraw.Draw(halo)
    hd.ellipse([176, 176, 848, 848], fill=ACCENT + (38,))
    halo = halo.filter(ImageFilter.GaussianBlur(90))

    # 3) 合成
    img = Image.alpha_composite(tile, halo)
    img = Image.alpha_composite(img, glow)
    img = Image.alpha_composite(img, mid)
    img = Image.alpha_composite(img, core)

    # 4) 圆角遮罩（Windows 11 风格 squircle）
    mask = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, SIZE - 1, SIZE - 1], radius=232, fill=255)
    img.putalpha(mask)

    # 5) 输出
    png_path = ASSETS / "aurora.png"
    ico_path = ASSETS / "aurora.ico"
    img.save(png_path)
    img.save(ico_path, format="ICO",
             sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print(f"OK  {png_path}")
    print(f"OK  {ico_path}")


if __name__ == "__main__":
    main()
