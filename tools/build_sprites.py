"""スライム・ダンベル・プロテイン・ブロックの 絵を つくる（assets/sprites/ と js/item-art.js）

  python tools/build_sprites.py

必要: numpy / Pillow。ひかりを あてて 立体に 描く。大きさは ゲームの あたり判定に あわせて ある。
"""
import hashlib, json, math, os, re, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from build_backgrounds import rgb, lerp, smooth, ramp, vnoise
from build_goal import goal_art

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
OUT = os.path.join(REPO, "assets", "sprites")
DATA = os.path.join(REPO, "js", "item-art.js")
RES = 3   # 書き出しの 倍率
SS = 2    # かくときの 倍率
S = RES * SS


def norm3(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


LIGHT = norm3(np.array([-0.5, 0.72, 0.62], np.float32))  # 左上 てまえ から


def blank(w, h):
    return np.zeros((int(h * S), int(w * S), 4), np.float32)


def grid(w, h):
    return np.meshgrid((np.arange(int(w * S), dtype=np.float32) + 0.5) / S, (np.arange(int(h * S), dtype=np.float32) + 0.5) / S)


def over(dst, col, a):
    a = np.clip(a, 0, 1)[..., None]
    col = np.broadcast_to(col, dst.shape[:2] + (3,))
    dst[..., :3] = col * a + dst[..., :3] * (1 - a)
    dst[..., 3:] = a + dst[..., 3:] * (1 - a)
    return dst


def under(dst, col, a):
    a = np.clip(a, 0, 1)[..., None] * (1 - dst[..., 3:])
    dst[..., :3] += np.broadcast_to(col, dst.shape[:2] + (3,)) * a
    dst[..., 3:] += a
    return dst


def outline(img, color, px):
    """まわりに ふちどり（背景に まけない ように）"""
    a = Image.fromarray((img[..., 3] * 255).astype(np.uint8))
    size = int(px * S) * 2 + 1
    fat = np.asarray(a.filter(ImageFilter.MaxFilter(size)).filter(ImageFilter.GaussianBlur(S * 0.35)), np.float32) / 255
    return under(img, rgb(color), fat)


def down(img):
    h, w = img.shape[0] // SS * SS, img.shape[1] // SS * SS
    d = img[:h, :w].reshape(h // SS, SS, w // SS, SS, 4).mean((1, 3))
    col = d[..., :3] / np.maximum(d[..., 3:], 1e-4)
    return (np.clip(np.concatenate([col, d[..., 3:]], -1), 0, 1) * 255 + 0.5).astype(np.uint8)


def save(name, frames, w, h, data, q=92):
    out = np.concatenate([down(f) for f in frames], axis=1)
    path = os.path.join(OUT, name + ".webp")
    Image.fromarray(out, "RGBA").save(path, "WEBP", quality=q, alpha_quality=95, method=6)
    with open(path, "rb") as fp:
        tag = hashlib.sha1(fp.read()).hexdigest()[:8]
    data[name] = {"src": f"assets/sprites/{name}.webp?h={tag}", "w": w, "h": h, "n": len(frames)}


# ---------------------------------------------------------------- 立体（レイマーチング）
def march(w, h, cx, cy, sdf, depth=80, steps=90):
    """正面から みた 立体。world: x は 右、y は 上、z は てまえ。(cx,cy) = 原点の 画面位置"""
    X, Y = grid(w, h)
    x, y = X - cx, cy - Y
    z = np.full_like(x, depth / 2)
    hit = np.zeros(x.shape, bool)
    mat = np.zeros(x.shape, np.int8)
    active = np.ones(x.shape, bool)
    closest = np.full(x.shape, 1e3, np.float32)
    for _ in range(steps):
        idx = np.nonzero(active)
        if not idx[0].size:
            break
        p = np.stack([x[idx], y[idx], z[idx]], -1)
        d, m = sdf(p)
        closest[idx] = np.minimum(closest[idx], d)
        done = d < 0.03
        sel = (idx[0][done], idx[1][done])
        hit[sel] = True
        mat[sel] = m[done]
        z[idx] -= np.where(done, 0, np.maximum(d * 0.85, 0.02))
        active[idx] = ~done & (z[idx] > -depth / 2)
    pos = np.stack([x, y, z], -1)[hit]
    e = 0.06
    n = np.stack([sdf(pos + k)[0] - sdf(pos - k)[0] for k in (np.array([e, 0, 0]), np.array([0, e, 0]), np.array([0, 0, e]))], -1)
    n = norm3(n).astype(np.float32)
    ao = np.ones(len(pos), np.float32)
    for dist, wgt in ((0.8, 0.45), (2.2, 0.3), (4.5, 0.15)):
        ao -= wgt * np.clip((dist - sdf(pos + n * dist)[0]) / dist, 0, 1)
    edge = np.clip(1 - closest * S, 0, 1)  # ふちの なめらかさ
    return hit, pos, n, mat[hit], np.clip(ao, 0, 1), edge


def env(r):
    """うつりこみ: 上は 空色、下は あたたかい じめん、左上に まど"""
    t = np.clip(r[:, 1] * 0.5 + 0.5, 0, 1)
    col = ramp(t, [(0, "#4a3020"), (0.42, "#c09a70"), (0.5, "#2a3450"), (0.62, "#7a98c8"), (1, "#eef6ff")])
    box = np.clip((r @ norm3(np.array([-0.55, 0.6, 0.55])) - 0.86) * 9, 0, 1)
    return col + box[:, None] * 0.9


def shade(n, ao, base, spec=0.5, power=40, metal=0.0, rim=0.25, rimc="#cfe4ff", amb=0.38):
    view = np.array([0, 0, 1], np.float32)
    diff = np.clip(n @ LIGHT, 0, 1)
    half = norm3(LIGHT + view)
    sp = np.clip(n @ half, 0, 1) ** power * spec
    refl = 2 * (n @ view)[:, None] * n - view
    hemi = 0.5 + 0.5 * n[:, 1]
    col = base * ((amb * (0.55 + 0.45 * hemi) + (1 - amb) * diff) * ao)[:, None]
    if metal:
        col = lerp(col, env(refl) * base * ao[:, None] * 1.25, metal)
    fres = (1 - np.clip(n @ view, 0, 1)) ** 3
    col = col + (fres * rim)[:, None] * rgb(rimc) + sp[:, None]
    return np.clip(col, 0, 1)


def rot(p, yaw, pitch):
    """ものを まわす（点を ぎゃくに まわす）"""
    c, s = math.cos(pitch), math.sin(pitch)
    y, z = p[:, 1] * c + p[:, 2] * s, -p[:, 1] * s + p[:, 2] * c
    c, s = math.cos(yaw), math.sin(yaw)
    x, z = p[:, 0] * c - z * s, p[:, 0] * s + z * c
    return np.stack([x, y, z], -1)


def cyl_x(p, x0, half, r, round_):
    """よこ向きの 円柱（かど まる）"""
    dr = np.sqrt(p[:, 1] ** 2 + p[:, 2] ** 2) - r + round_
    dx = np.abs(p[:, 0] - x0) - half + round_
    return np.minimum(np.maximum(dr, dx), 0) + np.sqrt(np.maximum(dr, 0) ** 2 + np.maximum(dx, 0) ** 2) - round_


def cyl_y(p, y0, half, r, round_):
    dr = np.sqrt(p[:, 0] ** 2 + p[:, 2] ** 2) - r + round_
    dy = np.abs(p[:, 1] - y0) - half + round_
    return np.minimum(np.maximum(dr, dy), 0) + np.sqrt(np.maximum(dr, 0) ** 2 + np.maximum(dy, 0) ** 2) - round_


def union(parts):
    d = np.stack([q[0] for q in parts])
    i = d.argmin(0)
    return d[i, np.arange(d.shape[1])], np.array([q[1] for q in parts], np.int8)[i]


def paint3d(w, h, hit, edge, cols):
    img = blank(w, h)
    img[hit, :3] = cols
    img[hit, 3] = 1
    return img


# ---------------------------------------------------------------- ダンベル
def dumbbell_frame(yaw, w=60, h=40, pitch=0.1):
    """小さく うつっても ダンベルと わかる ように、ぼうを 長めに、色は 少なく"""
    def sdf(p):
        q = rot(p, yaw, pitch)
        ax = np.abs(q[:, 0])
        m = np.stack([ax, q[:, 1], q[:, 2]], -1)
        knurl = np.where(ax < 8, 0.14 * np.sin(q[:, 0] * 4.6), 0)
        parts = [
            (cyl_x(q, 0, 14, 3.6, 0.9) - knurl, 0),
            (cyl_x(m, 13.6, 3.6, 14.6, 2.8), 1),
            (cyl_x(m, 20.6, 2.9, 10.4, 2.3), 1),
            (cyl_x(m, 24.4, 1.4, 4.4, 1.0), 0),
        ]
        d, mat = union(parts)
        return d * 0.9, mat

    hit, pos, n, mat, ao, edge = march(w, h, w / 2, h / 2, sdf)
    col = np.zeros((len(pos), 3), np.float32)
    for k, kw in ((0, dict(base=rgb("#eef2fc"), spec=0.9, power=50, metal=0.6, rim=0.3, amb=0.6)),
                  (1, dict(base=rgb("#ff2038"), spec=0.95, power=30, metal=0.0, rim=0.55, rimc="#ffb0a0", amb=0.72))):
        s = mat == k
        if s.any():
            col[s] = shade(n[s], ao[s], **kw)
    img = paint3d(w, h, hit, edge, col)
    return outline(img, "#2a0618", 1.5)


# ---------------------------------------------------------------- プロテイン
def protein_frame(yaw, w=40, h=52, pitch=0.16):
    def sdf(p):
        q = rot(p, yaw, pitch)
        body = cyl_y(q, -4.5, 15.5, 12.6, 4.5)
        neck = cyl_y(q, 12.2, 2.2, 11.6, 0.8)
        lid = cyl_y(q, 16.6, 3.0, 12.4, 1.6)
        ridges = np.where(np.abs(q[:, 1] - 16.6) < 2.6, 0.22 * np.sin(np.arctan2(q[:, 0], q[:, 2]) * 30), 0)
        cap = cyl_y(q - np.array([4.5, 0, 1.5], np.float32), 21.2, 2.2, 4.6, 1.4)
        loop = np.sqrt((np.sqrt((q[:, 0] + 4.6) ** 2 + (q[:, 1] - 19.6) ** 2) - 3.4) ** 2 + q[:, 2] ** 2) - 1.25
        return union([(body, 0), (neck, 3), (lid - ridges, 1), (cap, 1), (loop, 1)])

    hit, pos, n, mat, ao, edge = march(w, h, w / 2, h / 2 - 1.5 + 1, sdf)
    q = rot(pos.astype(np.float32), yaw, pitch)
    ang = np.arctan2(q[:, 0], q[:, 2])
    u, v = ang * 12.6, q[:, 1] + 5.5
    body = np.tile(rgb("#eef4ff"), (len(pos), 1))
    liquid = (q[:, 1] < 6 + np.sin(ang * 2) * 0.8)
    body[liquid] = rgb("#ffd9e6")
    label = (q[:, 1] > -13.5) & (q[:, 1] < 3.0)
    body[label] = rgb("#ff1f52")
    body[label & ((np.abs(q[:, 1] - 3.0) < 1.4) | (np.abs(q[:, 1] + 13.5) < 1.4))] = rgb("#ffcf3c")
    hx, hy = u / 7.4, (v + 0.6) / 7.4
    heart = ((hx ** 2 + hy ** 2 - 0.62) ** 3 - hx ** 2 * hy ** 3 * 1.4) < 0
    body[label & heart] = rgb("#ffffff")
    ticks = (~label) & (q[:, 1] > -19) & (q[:, 1] < 9) & (np.abs(u - 9) < 2.2) & (np.mod(q[:, 1], 3.2) < 0.7)
    body[ticks] = rgb("#8aa0c8")
    col = np.zeros((len(pos), 3), np.float32)
    s = (mat == 0) | (mat == 3)
    col[s] = shade(n[s], ao[s], body[s] if True else None, spec=0.85, power=60, metal=0.06, rim=0.45, amb=0.7)
    s = mat == 1
    col[s] = shade(n[s], ao[s], rgb("#2f7cff"), spec=0.7, power=40, metal=0.15, rim=0.5, amb=0.55)
    col = np.clip(col * 1.28, 0, 1)  # ひろう ものは あかるく
    img = paint3d(w, h, hit, edge, col)
    return outline(img, "#1c2452", 1.1)


# ---------------------------------------------------------------- スライム
SW, SH, SG = 64, 56, 52  # 画像の 大きさと じめんの 高さ（まんなかが x=32）

SLIMES = {
    "meadow": ("#f6cfff", "#b45cf0", "#4a167e", "sprout"),
    "desert": ("#c2f8ff", "#22aee2", "#07486e", "flower"),
    "snow": ("#ffc4b2", "#f04a38", "#6e1008", "cap"),
    "night": ("#e8ffb0", "#5cd832", "#14600e", "antenna"),
}


def slime_body(light, base, dark, kind):
    def sdf(p):
        x, y, z = p[:, 0], p[:, 1], p[:, 2]

        def ell(cx, cy, rx, ry, rz):
            k0 = np.sqrt(((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 + (z / rz) ** 2)
            k1 = np.sqrt(((x - cx) / rx ** 2) ** 2 + ((y - cy) / ry ** 2) ** 2 + (z / rz ** 2) ** 2)
            return k0 * (k0 - 1) / np.maximum(k1, 1e-6)

        def smin(a, b, k):
            h_ = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
            return lerp(b, a, h_) - k * h_ * (1 - h_)

        d = ell(0, 16, 21.5, 20.5, 19)
        d = smin(d, ell(0, 4.5, 25, 8.5, 21), 7)
        d = smin(d, ell(-14, 2.5, 8, 4.5, 10), 4)
        d = smin(d, ell(15, 2.2, 7, 4, 10), 4)
        d = np.maximum(d, -y)  # そこは たいら
        return d, np.zeros(len(p), np.int8)

    hit, pos, n, mat, ao, edge = march(SW, SH, SW / 2, SG, sdf, depth=60)
    y01 = np.clip(pos[:, 1] / 36, 0, 1)
    view = n[:, 2].clip(0, 1)
    diff = np.clip(n @ LIGHT, 0, 1)
    col = ramp(np.clip(diff * 0.75 + y01 * 0.18 + 0.08, 0, 1), [(0, dark), (0.5, base), (1, light)])
    # ゼリー: 下の ほうから ひかりが すけて みえる
    sss = np.clip(1 - y01 * 1.7, 0, 1) * np.clip(view * 1.2 - 0.1, 0, 1) * np.clip(1 - np.abs(pos[:, 0]) / 24, 0, 1)
    col = lerp(col, rgb(light), (sss * 0.75)[:, None])
    fres = (1 - view) ** 2.2
    col = lerp(col, rgb(dark), (fres * 0.55)[:, None])
    back = np.clip(n @ norm3(np.array([0.75, -0.15, -0.35], np.float32)), 0, 1) ** 2
    col = col + back[:, None] * rgb(light) * 0.6
    half = norm3(LIGHT + np.array([0, 0, 1], np.float32))
    spec = np.clip(n @ half, 0, 1)
    col = col + (smooth(0.955, 0.985, spec) * 0.8 * smooth(14, 22, pos[:, 1]) + spec ** 12 * 0.16)[:, None]
    img = paint3d(SW, SH, hit, edge, np.clip(col, 0, 1))

    X, Y = grid(SW, SH)
    x, y = X - SW / 2, SG - Y

    def disc(cx, cy, rx, ry):
        return np.clip((1 - np.sqrt(((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2)) * min(rx, ry) * S + 0.5, 0, 1)

    # なかの あわ
    inside = img[..., 3]
    for bx, by, r in ((14, 9, 2.3), (17.5, 15, 1.2), (-16, 7, 1.5), (9, 4.5, 1.0)):
        ring = disc(bx, by, r, r) - disc(bx + 0.25, by - 0.25, r * 0.66, r * 0.66)
        over(img, rgb(light), ring * 0.75 * inside)
        over(img, rgb("#ffffff"), disc(bx - r * 0.35, by + r * 0.35, r * 0.28, r * 0.28) * 0.9 * inside)
    over(img, rgb("#ffffff"), disc(-11.5, 27.5, 4.6, 3.0) * 0.92 * inside)
    over(img, rgb("#ffffff"), disc(-15, 21.5, 1.6, 1.8) * 0.9 * inside)
    outline(img, dark, 1.2)

    # あたまの かざり
    top = blank(SW, SH)
    im = Image.new("RGBA", (top.shape[1], top.shape[0]), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    def P(px, py):
        return ((px + SW / 2) * S, (SG - py) * S)

    def E(cx, cy, rx, ry, c):
        d.ellipse([P(cx - rx, cy + ry), P(cx + rx, cy - ry)], fill=c)

    def leaf(cx, cy, ang, ln, wd, c0, c1):
        u = (math.cos(ang), math.sin(ang))
        v = (-u[1], u[0])
        pts = [P(cx + u[0] * t * ln + v[0] * s * wd * math.sin(t * math.pi), cy + u[1] * t * ln + v[1] * s * wd * math.sin(t * math.pi))
               for s, ts in ((1, np.linspace(0, 1, 14)), (-1, np.linspace(1, 0, 14))) for t in ts]
        d.polygon(pts, fill=c0, outline=c1)
        d.line([P(cx, cy), P(cx + u[0] * ln * 0.75, cy + u[1] * ln * 0.75)], fill=c1, width=int(0.6 * S))

    if kind == "sprout":
        d.line([P(1, 35), P(2, 41)], fill="#2f7a34", width=int(1.8 * S))
        leaf(2, 40, 0.45, 12, 4.4, "#8ee05a", "#2f7a34")
        leaf(2, 40, 2.55, 10, 3.8, "#6cc84a", "#2f7a34")
    elif kind == "flower":
        for k in range(6):
            a = k / 6 * 6.283
            E(9 + math.cos(a) * 4, 36 + math.sin(a) * 3.4, 3.2, 2.8, "#ff8fc0")
        E(9, 36, 2.6, 2.4, "#ffe25a")
    elif kind == "cap":
        d.chord([P(-13, 41), P(13, 27)], 180, 360, fill="#f8fcff")
        for cx, r in ((-10, 3.4), (-4, 4.2), (3, 3.6), (9.5, 3.2)):
            E(cx, 33.6, r, r * 0.8, "#f8fcff")
        E(-4, 38, 4, 2, "#ffffff")
        E(1, 42.5, 3.2, 3.2, "#cfe2f8")
        E(0.4, 43.2, 2.2, 2.2, "#ffffff")
    else:
        d.line([P(0, 34), P(3, 43)], fill="#245a2a", width=int(1.6 * S))
        E(3.4, 44.6, 3.6, 3.6, "#ffd23c")
        E(2.4, 45.6, 1.3, 1.3, "#fff8c8")
    arr = np.asarray(im, np.float32) / 255
    top[..., :3] = arr[..., :3] * arr[..., 3:]
    top[..., 3] = arr[..., 3]
    a = top[..., 3:]
    col = top[..., :3] / np.maximum(a, 1e-4)
    over(img, col, a[..., 0])
    if kind == "antenna":
        glow = np.clip(1 - np.sqrt((x - 3.4) ** 2 + (y - 44.6) ** 2) / 9, 0, 1) ** 2
        under(img, rgb("#ffe870"), glow * 0.8)
    return img


def face(kind, ink="#1c0f2a"):
    im = Image.new("RGBA", (int(SW * S), int(SH * S)), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    def P(px, py):
        return ((px + SW / 2) * S, (SG - py) * S)

    def E(cx, cy, rx, ry, c):
        d.ellipse([P(cx - rx, cy + ry), P(cx + rx, cy - ry)], fill=c)

    def L(pts, w=1.5, c=ink):
        q = [P(*p) for p in pts]
        d.line(q, fill=c, width=int(w * S), joint="curve")
        for px, py in (q[0], q[-1]):
            r = w * S / 2
            d.ellipse([px - r, py - r, px + r, py + r], fill=c)

    for side in (-1, 1):
        cx, cy = side * 8.4, 18.5
        if kind == "normal":
            E(cx, cy, 4.9, 6.3, ink)
            E(cx + 0.2, cy - 2.2, 3.2, 3.2, "#4a2a6a")
            E(cx - 1.5, cy + 2.4, 1.9, 2.2, "#ffffff")
            E(cx + 1.7, cy - 2.6, 1.0, 1.0, "#ffffff")
        elif kind == "blink":
            L([(cx - 4, cy + 0.5), (cx - 1.5, cy - 1.6), (cx + 1.5, cy - 1.6), (cx + 4, cy + 0.5)], 1.8)
        else:
            L([(cx - 3.4, cy + 3.4), (cx + 3.4, cy - 3.4)], 2.0)
            L([(cx + 3.4, cy + 3.4), (cx - 3.4, cy - 3.4)], 2.0)
        E(side * 14.8, 11.6, 3.4, 2.0, (255, 100, 130, 150))
    if kind == "dead":
        L([(-4, 7.5), (-2, 9), (0, 7.5), (2, 9), (4, 7.5)], 1.3)
    else:
        d.chord([P(-4.2, 14.2), P(4.2, 6.2)], 0, 180, fill="#5a0c28")
        E(0, 7.6, 2.3, 1.2, "#ff7a90")
        L([(-4.3, 10.2), (4.3, 10.2)], 1.2)
    arr = np.asarray(im, np.float32) / 255
    img = blank(SW, SH)
    img[..., :3] = arr[..., :3] * arr[..., 3:]
    img[..., 3] = arr[..., 3]
    return img


# ---------------------------------------------------------------- タイル（でこぼこに 光を あてる）
def rbox(x, y, cx, cy, hw, hh, r):
    qx, qy = np.abs(x - cx) - hw + r, np.abs(y - cy) - hh + r
    return np.minimum(np.maximum(qx, qy), 0) + np.sqrt(np.maximum(qx, 0) ** 2 + np.maximum(qy, 0) ** 2) - r


def cover(d):
    """形の マスク（d<0 が 中）"""
    return np.clip(0.5 - d * S, 0, 1)


def bevel(d, r):
    """ふちから r の あいだを まるく もりあげた 高さ"""
    t = np.clip(-d / r, 0, 1)
    return np.sqrt(np.maximum(0, 1 - (1 - t) ** 2)) * r


def relight(h, base, spec=0.25, power=18, amb=0.5, strength=1.0):
    gy, gx = np.gradient(h * S)
    n = norm3(np.stack([-gx * strength, gy * strength, np.ones_like(h)], -1))
    diff = np.clip(n @ LIGHT, 0, 1) / LIGHT[2]
    half = norm3(LIGHT + np.array([0, 0, 1], np.float32))
    sp = np.clip(n @ half, 0, 1) ** power
    flat = half[2] ** power
    col = base * (amb + (1 - amb) * diff)[..., None] + (np.clip(sp - flat, 0, 1) * spec)[..., None]
    return np.clip(col, 0, 1)


def noise(X, Y, cell, seed, octaves=4, period=64):
    """よこ period で つながる ノイズ"""
    total, amp, nrm = 0, 1.0, 0.0
    n = max(1, int(round(period / cell)))
    for o in range(octaves):
        k = n * 2 ** o
        total = total + amp * vnoise(X / period * k, Y / period * k, k, seed + o * 13)
        nrm += amp
        amp *= 0.55
    return total / nrm


def stone(img, X, Y, d, colors, seed, r=5, rough=1.0, spec=0.2, power=16, extra=0):
    """かど まるの 石（レンガ）1こ"""
    n1 = noise(X, Y, 16, seed)
    n2 = noise(X, Y, 4, seed + 1)
    d2 = d + (noise(X, Y, 8, seed + 2) - 0.5) * 1.6 * rough
    h = bevel(d2, r) + (n1 - 0.5) * 2.2 * rough + (n2 - 0.5) * 0.9 * rough + extra
    base = ramp(np.clip(n1 * 1.5 - 0.25 + (n2 - 0.5) * 0.5, 0, 1), [(0, colors[0]), (0.5, colors[1]), (1, colors[2])])
    col = relight(h, base, spec, power)
    over(img, col, cover(d2))


def brick_tile(theme):
    X, Y = grid(64, 64)
    img = blank(64, 64)
    if theme == "meadow":
        over(img, ramp(noise(X, Y, 4, 3), [(0, "#6a3c1e"), (1, "#a8764a")]), np.ones_like(X))
        k = 0
        for row, xs in ((0, (0, 32)), (32, (-16, 16, 48))):
            for x0 in xs:
                seed = 20 + (k if x0 < 48 else 2)  # -16 と 48 は おなじ レンガ（よこに つながる）
                xx = X + 64 if (x0 == -16) else X
                bx = 48 if x0 == -16 else x0
                for shift in ((0, -64) if bx == 48 else (0,)):
                    d = rbox(X - shift, Y, bx + 16, row + 16, 14.6, 14.4, 5)
                    stone(img, X, Y, d, ("#c8642a", "#ea9444", "#ffbe6a"), seed, r=5, rough=1.1)
                k += 1
    elif theme == "desert":
        over(img, rgb("#7a4420"), np.ones_like(X))
        d = rbox(X, Y, 32, 32, 30.8, 30.8, 6)
        rr = np.sqrt((X - 32) ** 2 + (Y - 32) ** 2)
        ang = np.arctan2(Y - 32, X - 32)
        carve = -2.4 * np.exp(-((rbox(X, Y, 32, 32, 23, 23, 4)) / 1.4) ** 2)
        carve += 2.6 * smooth(8.5, 6.5, rr) - 1.8 * np.exp(-((rr - 11) / 1.3) ** 2)
        carve += 2.0 * smooth(0.45, 0.8, np.cos(ang * 8)) * smooth(12.5, 14, rr) * smooth(20, 18, rr)
        stone(img, X, Y, d, ("#c8823c", "#eeac62", "#ffd494"), 31, r=6, rough=0.8, extra=carve)
        over(img, rgb("#5a2c10"), np.exp(-((rbox(X, Y, 32, 32, 23, 23, 4)) / 0.9) ** 2) * 0.35)
    elif theme == "snow":
        over(img, rgb("#2c6aa8"), np.ones_like(X))
        d = rbox(X, Y, 32, 32, 31.2, 31.2, 9)
        rng = np.random.default_rng(5)
        pts = rng.uniform(-6, 70, (11, 2))
        dist = np.sqrt((X[..., None] - pts[:, 0]) ** 2 + (Y[..., None] - pts[:, 1]) ** 2)
        near = np.argsort(dist, -1)[..., :2]
        d1 = np.take_along_axis(dist, near[..., :1], -1)[..., 0]
        d2 = np.take_along_axis(dist, near[..., 1:], -1)[..., 0]
        facet = rng.uniform(0, 1, 11)[near[..., 0]]
        base = ramp(np.clip(1 - Y / 64 + (facet - 0.5) * 0.45, 0, 1), [(0, "#4c9ad8"), (0.5, "#94d2fa"), (1, "#e4f8ff")])
        h = bevel(d, 9) + facet * 0.8 + (noise(X, Y, 8, 7) - 0.5) * 1.4
        over(img, relight(h, base, spec=0.85, power=26, amb=0.62), cover(d))
        over(img, rgb("#ffffff"), np.exp(-((d2 - d1) / 0.7) ** 2) * 0.4 * cover(d + 6))
        streak = np.exp(-((X + Y - 30) / 4.5) ** 2) + 0.6 * np.exp(-((X + Y - 43) / 1.8) ** 2)
        over(img, rgb("#ffffff"), streak * 0.42 * cover(d + 4))
        over(img, rgb("#eafaff"), np.exp(-((d + 2.6) / 1.0) ** 2) * 0.55)
    else:
        over(img, rgb("#0e0a2a"), np.ones_like(X))
        d = rbox(X, Y, 32, 32, 31, 31, 7)
        panel = rbox(X, Y, 32, 32, 22, 22, 5)
        h = bevel(d, 6) - 3.0 * smooth(1.5, -1.5, panel) + (noise(X, Y, 4, 41) - 0.5) * 0.5
        base = ramp(Y / 64, [(0, "#6a5ac8"), (0.5, "#453894"), (1, "#2a2066")])
        base = lerp(base, rgb("#1a1448"), smooth(1, -1, panel)[..., None])
        over(img, relight(h, base, spec=0.55, power=22), cover(d))
        neon = np.exp(-((rbox(X, Y, 32, 32, 26, 26, 6)) / 1.0) ** 2)
        halo = np.exp(-((rbox(X, Y, 32, 32, 26, 26, 6)) / 3.2) ** 2)
        over(img, rgb("#ff4fd8"), halo * 0.45)
        over(img, lerp(rgb("#ff4fd8"), rgb("#ffffff"), 0.55), neon * 0.95)
        lines = np.zeros_like(X)
        for (x0, y0, x1, y1) in ((14, 21, 27, 21), (27, 21, 34, 31), (34, 31, 50, 31), (14, 44, 24, 44), (24, 44, 31, 38), (40, 46, 50, 46)):
            px, py = x1 - x0, y1 - y0
            t = np.clip(((X - x0) * px + (Y - y0) * py) / (px * px + py * py), 0, 1)
            lines = np.maximum(lines, np.exp(-(np.sqrt((X - x0 - t * px) ** 2 + (Y - y0 - t * py) ** 2) / 0.9) ** 2))
        for cx, cy in ((14, 21), (50, 31), (14, 44), (50, 46)):
            lines = np.maximum(lines, cover(np.sqrt((X - cx) ** 2 + (Y - cy) ** 2) - 2.2))
        over(img, rgb("#6af4ff"), lines * 0.95)
        for cx, cy in ((8, 8), (56, 8), (8, 56), (56, 56)):
            rr = np.sqrt((X - cx) ** 2 + (Y - cy) ** 2)
            over(img, relight(bevel(rr - 2.6, 2.6), rgb("#b8acf0"), 0.6, 20), cover(rr - 2.6))
    return img


def plank_tile(theme):
    X, Y = grid(64, 28)
    img = blank(64, 28)
    over(img, rgb("#000000"), cover(rbox(X, Y, 32, 17, 31, 8.5, 5)) * 0.28)
    d = rbox(X, Y, 32, 13, 31.3, 9, 5)
    wood = {"meadow": ("#8a5024", "#c8844a", "#e8aa6c"), "desert": ("#7a4418", "#b97838", "#dc9e5c"),
            "snow": ("#5a3624", "#8f6448", "#b48a6a"), "night": ("#22264c", "#474d80", "#7880b8")}[theme]
    if theme == "night":
        grain = noise(X, Y, 8, 61)
    else:
        grain = noise(X * 0.5, Y * 4 + noise(X, Y, 16, 62) * 14, 16, 63, period=32)
    base = ramp(np.clip(grain * 1.7 - 0.35, 0, 1), [(0, wood[0]), (0.5, wood[1]), (1, wood[2])])
    h = bevel(d, 4.5) + (grain - 0.5) * 1.1
    over(img, relight(h, base, 0.3 if theme != "night" else 0.6, 16), cover(d))
    over(img, rgb(wood[0]) * 0.55, np.exp(-((d + 0.2) / 0.8) ** 2) * 0.8)
    for cx in (7.5, 56.5):
        rr = np.sqrt((X - cx) ** 2 + (Y - 14.5) ** 2)
        over(img, relight(bevel(rr - 2.4, 2.4), rgb("#9aa2b4"), 0.7, 24), cover(rr - 2.4))
    wave = X / 64 * 2 * math.pi
    if theme == "meadow":
        edge = 6.4 + 1.6 * np.sin(wave * 3) + 1.0 * np.sin(wave * 7 + 1)
        over(img, rgb("#2f7a28"), cover(Y - edge - 1.2) * cover(rbox(X, Y, 32, 8, 31.6, 7, 3.5)))
        g = ramp(np.clip((Y - 1) / 7, 0, 1), [(0, "#c8f470"), (0.5, "#84d048"), (1, "#56ac36")])
        over(img, g * (0.88 + 0.24 * noise(X, Y, 4, 64))[..., None], cover(Y - edge) * cover(rbox(X, Y, 32, 8, 31.6, 7, 3.5)))
    elif theme == "desert":
        edge = 5.8 + 0.8 * np.sin(wave * 2) + 0.5 * np.sin(wave * 5)
        g = ramp(np.clip((Y - 1) / 6, 0, 1), [(0, "#fff0c0"), (1, "#e8b868")])
        over(img, g * (0.9 + 0.2 * noise(X, Y, 2, 65, 3))[..., None], cover(Y - edge) * cover(rbox(X, Y, 32, 7.5, 31.4, 6, 3)))
    elif theme == "snow":
        edge = 7.2 + 3.2 * np.clip(np.sin(wave * 3 + 0.6), 0, 1) + 0.8 * np.sin(wave * 5)
        cap = np.maximum(rbox(X, Y, 32, 10, 31.7, 9, 5), Y - edge)
        base = ramp(np.clip((Y - 2) / 9, 0, 1), [(0, "#ffffff"), (0.6, "#eaf4ff"), (1, "#b8d2f0")])
        over(img, relight(bevel(cap, 3.5) * 0.8, base, 0.3, 14, 0.72), cover(cap))
    else:
        neon = cover(np.abs(Y - 4.4) - 1.6)
        halo = np.exp(-((Y - 4.4) / 3.0) ** 2)
        inx = cover(np.abs(X - 32) - 31)
        over(img, rgb("#ff4fd8"), halo * 0.55 * inx)
        over(img, lerp(rgb("#ff4fd8"), rgb("#ffffff"), 0.6), neon * inx)
    return img


WALL_W, WALL_H = 96, 620
WALLS = {
    "meadow": (("#76849c", "#a6b4c8", "#d8e2f0"), "#5ff0ff", "#6cc24a"),
    "desert": (("#a86c34", "#d69c5e", "#f6cc94"), "#ffe14a", None),
    "snow": (("#6a84a8", "#9cb4d0", "#d8e8fa"), "#ff7af0", "#ffffff"),
    "night": (("#343a68", "#50588c", "#8088bc"), "#3ff6ff", None),
}


def wall_tile(theme):
    colors, rune, moss = WALLS[theme]
    X, Y = grid(WALL_W, WALL_H)
    img = blank(WALL_W, WALL_H)
    x0, ww = 12, 72
    over(img, rgb("#000000"), cover(rbox(X, Y, x0 + 6 + ww / 2, WALL_H / 2, ww / 2, WALL_H / 2 + 8, 4)) * 0.26)
    over(img, rgb(colors[0]) * 0.45, cover(rbox(X, Y, x0 + ww / 2, WALL_H / 2, ww / 2 - 1.5, WALL_H / 2 + 8, 3)))
    rng = np.random.default_rng(8)
    y, row = WALL_H, 0
    while y > 0:
        h = 46
        y -= h
        split = [(0, ww)] if row % 2 == 0 else [(0, ww / 2), (ww / 2, ww / 2)]
        for sx, sw in split:
            ya, yb = max(0, int((y - 4) * S)), min(img.shape[0], int((y + h + 4) * S))
            if yb <= ya:
                continue
            sub, xx, yy = img[ya:yb], X[ya:yb], Y[ya:yb]
            d = rbox(xx, yy, x0 + sx + sw / 2, y + h / 2, sw / 2 - 1.4, h / 2 - 1.4, 7)
            stone(sub, xx, yy, d, colors, 70 + int(rng.integers(40)), r=6, rough=1.3, spec=0.3 if theme != "night" else 0.6)
            if rng.random() < 0.45:
                cx, cy = x0 + sx + rng.uniform(8, sw - 8), y + 7
                crack = np.full(xx.shape, 1e3, np.float32)
                for _ in range(3):
                    nx, ny = cx + rng.uniform(-8, 8), cy + rng.uniform(6, 13)
                    px, py = nx - cx, ny - cy
                    t = np.clip(((xx - cx) * px + (yy - cy) * py) / (px * px + py * py), 0, 1)
                    crack = np.minimum(crack, np.sqrt((xx - cx - t * px) ** 2 + (yy - cy - t * py) ** 2))
                    cx, cy = nx, ny
                over(sub, rgb(colors[0]) * 0.5, np.exp(-(crack / 0.8) ** 2) * 0.8 * cover(d + 2))
            if moss and rng.random() < 0.4:
                mx = x0 + sx + rng.uniform(6, sw * 0.5)
                edge = y + 6 + 5 * noise(xx, yy, 8, 90) + 2 * np.sin(xx * 0.5)
                m = cover(yy - edge) * cover(rbox(xx, yy, mx + 12, y + 7, 17, 7, 6))
                base = lerp(rgb(moss), rgb(moss) * 0.62, noise(xx, yy, 3, 91)[..., None]) if theme != "snow" else ramp(np.clip((yy - y) / 12, 0, 1), [(0, "#ffffff"), (1, "#bcd4f4")])
                over(sub, base, m)
        row += 1
    # まほうの みぞ
    cx = x0 + ww / 2
    for yy0 in range(10, WALL_H - 250, 28):
        ya, yb = int((yy0 - 8) * S), int((yy0 + 26) * S)
        sub, xx, yy = img[ya:yb], X[ya:yb], Y[ya:yb]
        d = np.full(xx.shape, 1e3, np.float32)
        for ax, ay, bx, by in ((cx, yy0, cx + 8, yy0 + 9), (cx + 8, yy0 + 9, cx, yy0 + 18)):
            px, py = bx - ax, by - ay
            t = np.clip(((xx - ax) * px + (yy - ay) * py) / (px * px + py * py), 0, 1)
            d = np.minimum(d, np.sqrt((xx - ax - t * px) ** 2 + (yy - ay - t * py) ** 2))
        over(sub, rgb("#10142a"), cover(d - 3.4) * 0.7)
        over(sub, rgb(rune), np.exp(-(d / 4.2) ** 2) * 0.55)
        over(sub, lerp(rgb(rune), rgb("#ffffff"), 0.55), cover(d - 1.3))
    # てつの おび
    for by in (WALL_H - 60, WALL_H - 330):
        d = rbox(X, Y, cx, by + 8, ww / 2 + 6, 8.5, 4)
        base = ramp(np.clip((Y - by) / 16, 0, 1), [(0, "#aab4c8"), (0.45, "#6a7488"), (0.55, "#4a5266"), (1, "#6a7286")])
        over(img, rgb("#000000"), cover(d - 2) * 0.3 * (Y > by + 8))
        over(img, relight(bevel(d, 3.5) + (noise(X, Y, 4, 95) - 0.5) * 0.5, base, 0.7, 22), cover(d))
        for bx in np.arange(x0, x0 + ww + 1, 18):
            rr = np.sqrt((X - bx) ** 2 + (Y - by - 8) ** 2)
            over(img, relight(bevel(rr - 2.9, 2.9), rgb("#d8deea"), 0.8, 24), cover(rr - 2.9))
    # もんしょうの だい（金の わ）
    cy = WALL_H - 194
    rr = np.sqrt((X - cx) ** 2 + (Y - cy) ** 2)
    over(img, rgb("#000000"), np.exp(-((rr - 34) / 7) ** 2) * 0.4)
    over(img, ramp(np.clip(rr / 31, 0, 1), [(0, "#4a5074"), (1, "#14172a")]), cover(rr - 33))
    ring = np.abs(rr - 34) - 5.2
    over(img, relight(bevel(ring, 4.5), ramp(np.clip((Y - cy + 40) / 80, 0, 1), [(0, "#ffe8a0"), (0.5, "#eab440"), (1, "#a87014")]), 0.85, 24), cover(ring))
    for k in range(8):
        a = k / 8 * 2 * math.pi + math.pi / 8
        r2 = np.sqrt((X - cx - math.cos(a) * 34) ** 2 + (Y - cy - math.sin(a) * 34) ** 2)
        over(img, relight(bevel(r2 - 2.2, 2.2), rgb(rune), 0.9, 26), cover(r2 - 2.2))
    return img


# ---------------------------------------------------------------- こたえの ブロック
BLOCKS = {"meadow": ("#8aeaff", "#1f7cea", "#0b2f7a"), "desert": ("#94ffdc", "#0d968e", "#044a46"),
          "snow": ("#ffbcf8", "#8a2ee6", "#3b0f6a"), "night": ("#ffdc78", "#f8407e", "#5a0a3a")}


def answer_block(top, bot, line, wrong=False):
    """64 の 大きさの 絵（ゲームで ブロックの 大きさに ひろげる）。まわり 4 は よはく"""
    X, Y = grid(68, 68)
    img = blank(68, 68)
    c = 34
    d = rbox(X, Y, c, c, 30, 30, 13)
    over(img, rgb("#000000"), cover(rbox(X, Y, c + 1.5, c + 4.5, 29.5, 29.5, 13)) * 0.32)
    over(img, rgb(line if not wrong else "#2e323c"), cover(d - 1.4))
    # そとわく（金属）
    frame = ramp(np.clip((Y - 4) / 60, 0, 1), [(0, "#fff6c0"), (0.45, "#ffcf4a"), (0.55, "#e0a020"), (1, "#ffc850")]) if not wrong \
        else ramp(np.clip((Y - 4) / 60, 0, 1), [(0, "#c8ced8"), (0.5, "#8a92a2"), (1, "#a4acba")])
    inner = rbox(X, Y, c, c, 23.5, 23.5, 8)
    h = bevel(np.maximum(d, -inner), 3.4)
    over(img, relight(h, frame, 0.8, 22, 0.55), cover(d))
    over(img, rgb(line if not wrong else "#3a3e48"), cover(inner - 1.2))
    # まんなか（宝石の ような もりあがり）
    base = ramp(np.clip((Y - 10) / 48, 0, 1), [(0, top), (1, bot)]) if not wrong else ramp(np.clip((Y - 10) / 48, 0, 1), [(0, "#b0b6c2"), (1, "#666c7a")])
    qx, qy = np.abs(X - c) / 23.5, np.abs(Y - c) / 23.5
    facet = np.where(qy > qx, np.where(Y < c, 0.13, -0.11), np.where(X < c, 0.06, -0.05)) * smooth(0.58, 0.66, np.maximum(qx, qy))
    base = np.clip(base + facet[..., None], 0, 1)
    over(img, relight(bevel(inner, 7) * 0.55, base, 0.4, 18, 0.7), cover(inner))
    if not wrong:
        gloss = cover(rbox(X, Y, c, 22, 19, 8.5, 7)) * np.clip((32 - Y) / 18, 0, 1)
        over(img, rgb("#ffffff"), gloss * 0.6)
        under_light = np.exp(-(((X - c) / 17) ** 2 + ((Y - 54) / 7) ** 2)) * cover(inner + 1)
        over(img, rgb(top), under_light * 0.55)
        for sx, sy, r in ((16.5, 17, 3.6), (51.5, 46, 2.2)):
            star = np.exp(-(np.abs(X - sx) / (r * 0.16) + np.abs(Y - sy) / r) ** 1.0) + np.exp(-(np.abs(X - sx) / r + np.abs(Y - sy) / (r * 0.16)))
            over(img, rgb("#ffffff"), np.clip(star * 1.5, 0, 1) * cover(inner))
    else:
        for x0, y0, x1, y1 in ((16, 11, 27, 29), (27, 29, 20, 45), (58, 28, 43, 36), (43, 36, 47, 52)):
            px, py = x1 - x0, y1 - y0
            t = np.clip(((X - x0) * px + (Y - y0) * py) / (px * px + py * py), 0, 1)
            dist = np.sqrt((X - x0 - t * px) ** 2 + (Y - y0 - t * py) ** 2)
            over(img, rgb("#262a34"), np.exp(-(dist / 0.9) ** 2) * 0.85 * cover(d))
    for sx, sy in ((c - 26.2, c - 26.2), (c + 26.2, c - 26.2), (c - 26.2, c + 26.2), (c + 26.2, c + 26.2)):
        rr = np.sqrt((X - sx) ** 2 + (Y - sy) ** 2)
        over(img, relight(bevel(rr - 2.3, 2.3), rgb("#ffffff" if not wrong else "#c0c6d0"), 0.9, 30, 0.6), cover(rr - 2.3))
    return img


# ---------------------------------------------------------------- もんだいカードの わく
def frame_gold():
    """CSS の border-image 用（96 の 大きさ・きりわけは 32）。金の わく ＋ 四すみの びょう ＋ しろい なか"""
    X, Y = grid(96, 96)
    img = blank(96, 96)
    d = rbox(X, Y, 48, 48, 47.6, 47.6, 23)
    over(img, rgb("#35206e"), cover(d))
    gold = ramp(np.clip(Y / 96, 0, 1), [(0, "#fff3b0"), (0.5, "#ffc63a"), (1, "#e89c14")])
    inner = rbox(X, Y, 48, 48, 37.0, 37.0, 13)
    ring = np.maximum(d + 2.0, -inner)
    over(img, relight(bevel(ring, 4.5), gold, 0.85, 22, 0.6), cover(ring))
    over(img, rgb("#8a4e0c"), cover(inner - 1.4))
    face_ = rbox(X, Y, 48, 48, 35.6, 35.6, 11.6)
    over(img, rgb("#fdfbff"), cover(face_))
    over(img, rgb("#8a80c8"), np.clip(1 + face_ / 5, 0, 1) ** 2 * 0.3 * cover(face_))  # ふちの かげ
    for sx, sy in ((14.5, 14.5), (81.5, 14.5), (14.5, 81.5), (81.5, 81.5)):
        rr = np.sqrt((X - sx) ** 2 + (Y - sy) ** 2)
        over(img, rgb("#8a4e0c"), cover(rr - 5.0))
        over(img, relight(bevel(rr - 4.0, 4.0), rgb("#f6f8ff"), 0.9, 30, 0.62), cover(rr - 4.0))
    return img


def main():
    os.makedirs(OUT, exist_ok=True)
    data = {}
    print("dumbbell", flush=True)
    yaws = [math.radians(a) for a in np.linspace(-30, 30, 13)]
    frames = [dumbbell_frame(a) for a in yaws]
    save("dumbbell", frames, 60, 40, data)
    save("dumbbell_icon", [dumbbell_frame(math.radians(-14), w=56, h=34, pitch=0.1)], 56, 34, data)
    print("protein", flush=True)
    save("protein", [protein_frame(math.radians(a)) for a in np.linspace(-38, 38, 13)], 40, 52, data)
    print("slime", flush=True)
    for name, (light, base, dark, kind) in SLIMES.items():
        save(f"slime_{name}", [slime_body(light, base, dark, kind)], SW, SH, data)
    save("face_normal", [face("normal")], SW, SH, data)
    save("face_blink", [face("blink")], SW, SH, data)
    save("face_dead", [face("dead")], SW, SH, data)
    print("tiles", flush=True)
    for name in BLOCKS:
        save(f"block_{name}", [answer_block(*BLOCKS[name])], 68, 68, data)
        save(f"brick_{name}", [brick_tile(name)], 64, 64, data)
        save(f"plank_{name}", [plank_tile(name)], 64, 28, data)
        save(f"wall_{name}", [wall_tile(name)], WALL_W, WALL_H, data, q=90)
    save("block_wrong", [answer_block("#000000", "#000000", "#000000", wrong=True)], 68, 68, data)
    save("frame_gold", [frame_gold()], 96, 96, data, q=95)
    print("goal", flush=True)
    for name, frames, w, h, q in goal_art(sys.modules[__name__]):
        save(name, frames, w, h, data, q=q)
    css = os.path.join(REPO, "css", "quiz-art.css")
    with open(css, encoding="utf-8") as fp:
        text = fp.read()
    text = re.sub(r'(sprites/frame_gold\.webp\?h=)[0-9a-f]+', r"\g<1>" + data["frame_gold"]["src"].split("=")[1], text)
    with open(css, "w", encoding="utf-8", newline="\n") as fp:
        fp.write(text)
    with open(DATA, "w", encoding="utf-8", newline="\n") as fp:
        fp.write("'use strict';\n/* スライム・アイテム・ブロックの 画像（tools/build_sprites.py で 自動生成） */\n"
                 f"const ITEM_ART = {json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True)};\n")
    with open(DATA, "rb") as fp:
        tag = hashlib.sha1(fp.read()).hexdigest()[:8]
    index = os.path.join(REPO, "index.html")
    with open(index, encoding="utf-8") as fp:
        html = fp.read()
    html = re.sub(r'(js/item-art\.js\?v=)[^"]+', r"\g<1>" + tag, html)
    html = re.sub(r'(assets/sprites/dumbbell_icon\.webp\?h=)[0-9a-f]+', r"\g<1>" + data["dumbbell_icon"]["src"].split("=")[1], html)
    with open(css, "rb") as fp:
        html = re.sub(r'(css/quiz-art\.css\?v=)[^"]+', r"\g<1>" + hashlib.sha1(fp.read()).hexdigest()[:8], html)
    with open(index, "w", encoding="utf-8", newline="") as fp:
        fp.write(html)


if __name__ == "__main__":
    main()
