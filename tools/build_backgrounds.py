"""4つの ステージの はいけいを かきこんだ 画像に して assets/bg/ と js/bg-data.js を つくる

  python tools/build_backgrounds.py                … ぜんぶ
  python tools/build_backgrounds.py snow night     … その ステージだけ

必要: numpy / Pillow。看板の 字は 環境変数 BG_FONT（なければ IPAGothic）
レイヤーは 横 1920（ろんりピクセル）で つなぎめなく くりかえす。たかさ 768・じめんは y=576。
"""
import json, math, os, re, sys, hashlib
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
OUT = os.path.join(REPO, "assets", "bg")
DATA = os.path.join(REPO, "js", "bg-data.js")
W, H, GROUND = 1920, 768, 576
SS = 2  # かくときの 倍率（ちぢめて なめらかに する）
FONT_PATH = os.environ.get("BG_FONT") or "/usr/share/fonts/opentype/ipafont-gothic/ipagp.ttf"


def rgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32) / 255


def lerp(a, b, t):
    return a + (b - a) * t


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def ramp(t, stops):
    """t（配列）→ いろの グラデーション"""
    xs = [s[0] for s in stops]
    cs = np.stack([rgb(s[1]) for s in stops])
    return np.stack([np.interp(t, xs, cs[:, i]) for i in range(3)], axis=-1).astype(np.float32)


# ---------------------------------------------------------------- ノイズ（よこは くりかえし）
def _hash(ix, iy, seed):
    n = (ix.astype(np.uint32) * np.uint32(374761393)) ^ (iy.astype(np.uint32) * np.uint32(668265263)) ^ np.uint32(seed * 2246822519 & 0xFFFFFFFF)
    n = (n ^ (n >> np.uint32(13))) * np.uint32(1274126177)
    n ^= n >> np.uint32(16)
    return (n & np.uint32(0xFFFFFF)).astype(np.float32) / np.float32(0xFFFFFF)


def vnoise(u, v, period, seed):
    iu, iv = np.floor(u), np.floor(v)
    fu, fv = (u - iu).astype(np.float32), (v - iv).astype(np.float32)
    fu, fv = fu * fu * (3 - 2 * fu), fv * fv * (3 - 2 * fv)
    iu, iv = iu.astype(np.int64), iv.astype(np.int64)
    x0, x1 = iu % period, (iu + 1) % period
    y0, y1 = iv + 4096, iv + 4097
    a = lerp(_hash(x0, y0, seed), _hash(x1, y0, seed), fu)
    b = lerp(_hash(x0, y1, seed), _hash(x1, y1, seed), fu)
    return lerp(a, b, fv)


def fbm(x, y, cells, seed, octaves=5, gain=0.5, aspect=1.0):
    """x は 0..W。cells = よこ 1まいに 入る いちばん 大きい もようの かず"""
    size = W / cells
    total, amp, norm = 0, 1.0, 0.0
    for o in range(octaves):
        k = 2 ** o
        total = total + amp * vnoise(x / size * k, y / (size * aspect) * k, cells * k, seed + o * 17)
        norm += amp
        amp *= gain
    return total / norm


def ridged(x, y, cells, seed, octaves=6, aspect=1.0):
    size = W / cells
    total, amp, norm, prev = 0, 1.0, 0.0, 1.0
    for o in range(octaves):
        k = 2 ** o
        n = 1 - np.abs(2 * vnoise(x / size * k, y / (size * aspect) * k, cells * k, seed + o * 31) - 1)
        n = n * n
        total = total + amp * n * prev
        prev = np.clip(n * 1.6, 0, 1)
        norm += amp
        amp *= 0.52
    return total / norm


# ---------------------------------------------------------------- キャンバス
class Layer:
    def __init__(self, scale, h=H, w=W):
        self.scale = scale          # 書き出しの 倍率
        self.s = scale * SS         # かくときの 倍率
        self.W, self.H = w, h
        self.w, self.h = int(round(w * self.s)), int(round(h * self.s))
        self.a = np.zeros((self.h, self.w, 4), np.float32)  # かけた アルファ
        self.X = (np.arange(self.w, dtype=np.float32) + 0.5) / self.s
        self.Y = (np.arange(self.h, dtype=np.float32) + 0.5) / self.s

    def grid(self):
        return np.meshgrid(self.X, self.Y)

    def over(self, color, alpha, x0=0, y0=0):
        """color: (3,) か (h,w,3)、alpha: (h,w)。(x0,y0) は ピクセル位置。よこは まわりこむ"""
        h, w = alpha.shape
        ya, yb = max(0, y0), min(self.h, y0 + h)
        if yb <= ya:
            return
        cols = (np.arange(w) + x0) % self.w
        al = alpha[ya - y0:yb - y0][..., None]
        col = color if np.ndim(color) == 1 else color[ya - y0:yb - y0]
        src = np.concatenate([col * al, al], axis=-1).astype(np.float32)
        idx = np.ix_(np.arange(ya, yb), cols)
        self.a[idx] = src + self.a[idx] * (1 - al)

    def add(self, color, alpha, x0=0, y0=0):
        """ひかりを たす（すきとおった ところにも うっすら 色が のる）"""
        h, w = alpha.shape
        ya, yb = max(0, y0), min(self.h, y0 + h)
        if yb <= ya:
            return
        cols = (np.arange(w) + x0) % self.w
        al = np.clip(alpha[ya - y0:yb - y0], 0, 1)[..., None]
        idx = np.ix_(np.arange(ya, yb), cols)
        dst = self.a[idx]
        add = np.broadcast_to(color, al.shape[:2] + (3,)) * al
        out_a = dst[..., 3:] + al * (1 - dst[..., 3:])
        out_c = np.minimum(dst[..., :3] + add, out_a)
        self.a[idx] = np.concatenate([out_c, out_a], axis=-1)

    def mask(self, pts, blur=0.0, width=None):
        """多角形（width が あれば 線）の マスクと ピクセル位置"""
        p = np.array(pts, np.float32) * self.s
        pad = int((blur * 3 + (width or 0)) * self.s) + 3
        x0, y0 = int(p[:, 0].min()) - pad, int(p[:, 1].min()) - pad
        x1, y1 = int(p[:, 0].max()) + pad, int(p[:, 1].max()) + pad
        im = Image.new("L", (max(1, x1 - x0), max(1, y1 - y0)), 0)
        d = ImageDraw.Draw(im)
        q = [(float(a - x0), float(b - y0)) for a, b in p]
        if width:
            d.line(q, fill=255, width=max(1, int(width * self.s)), joint="curve")
        else:
            d.polygon(q, fill=255)
        if blur:
            im = im.filter(ImageFilter.GaussianBlur(blur * self.s))
        return np.asarray(im, np.float32) / 255, x0, y0

    def poly(self, pts, color, alpha=1.0, blur=0.0, width=None):
        m, x0, y0 = self.mask(pts, blur, width)
        self.over(rgb(color) if isinstance(color, str) else color, m * alpha, x0, y0)

    def shade_poly(self, pts, fn, alpha=1.0, blur=0.0):
        """fn(X, Y) → (h,w,3) の 色で ぬる"""
        m, x0, y0 = self.mask(pts, blur)
        h, w = m.shape
        X, Y = np.meshgrid((np.arange(w) + x0 + 0.5) / self.s, (np.arange(h) + y0 + 0.5) / self.s)
        self.over(fn(X, Y), m * alpha, x0, y0)

    def rect(self, x, y, w, h, color, alpha=1.0, blur=0.0):
        self.poly([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], color, alpha, blur)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0, blur=0.0, n=40):
        t = np.linspace(0, 2 * np.pi, n, endpoint=False)
        self.poly(np.stack([cx + np.cos(t) * rx, cy + np.sin(t) * ry], 1), color, alpha, blur)

    def glow(self, cx, cy, r, color, alpha=1.0, ry=None):
        ry = ry or r
        s = self.s
        x0, y0 = int((cx - r) * s), int((cy - ry) * s)
        w, h = int(2 * r * s) + 1, int(2 * ry * s) + 1
        xx = (np.arange(w) - r * s) / (r * s)
        yy = (np.arange(h) - ry * s) / (ry * s)
        d = np.sqrt(xx[None, :] ** 2 + yy[:, None] ** 2)
        a = np.clip(1 - d, 0, 1) ** 2 * alpha
        self.add(rgb(color), a.astype(np.float32), x0, y0)

    def stamp(self, sprite, x, y, sc=1.0, tint=None, tint_a=0.0, flip=False, alpha=1.0):
        """sprite = (PIL RGBA（ろんり 1px = SPR px）, ねもと x, ねもと y)"""
        im, ax, ay = sprite
        k = sc * self.s / SPR
        nw, nh = max(1, int(im.width * k)), max(1, int(im.height * k))
        r = im.resize((nw, nh), Image.BOX if k < 1 else Image.BILINEAR)
        if flip:
            r = r.transpose(Image.FLIP_LEFT_RIGHT)
            ax = im.width - ax
        arr = np.asarray(r, np.float32) / 255
        col, al = arr[..., :3], arr[..., 3] * alpha
        if tint is not None and tint_a:
            col = lerp(col, rgb(tint), tint_a)
        self.over(col, al, int(x * self.s - ax * k), int(y * self.s - ay * k))

    def fog(self, color, y0, y1, a0, a1):
        """y0→y1 で こさが a0→a1 の かすみ（えが ある ところだけ）"""
        a = np.interp(self.Y, [y0, y1], [a0, a1]).astype(np.float32)[:, None, None]
        c = rgb(color)
        self.a[..., :3] = self.a[..., :3] * (1 - a) + c * a * self.a[..., 3:]

    def bloom(self, emit, radius, strength):
        """emit (h,w,3) の ひかりを ぼかして たす"""
        small = 4
        sh, sw = self.h // small, self.w // small
        e = emit[:sh * small, :sw * small].reshape(sh, small, sw, small, 3).mean((1, 3))
        glow = blur_wrap(e, radius * self.s / small)
        up = np.stack([np.asarray(Image.fromarray(glow[..., i]).resize((self.w, self.h), Image.BILINEAR)) for i in range(3)], -1) * strength
        lum = np.clip(up.max(-1, keepdims=True), 0, 1)
        out_a = self.a[..., 3:] + lum * 0.8 * (1 - self.a[..., 3:])
        self.a = np.concatenate([np.minimum(self.a[..., :3] + up, out_a), out_a], -1).astype(np.float32)

    def save(self, name, q=86):
        h, w = self.h // SS * SS, self.w // SS * SS
        d = self.a[:h, :w].reshape(h // SS, SS, w // SS, SS, 4).mean((1, 3))
        a = d[..., 3]
        rows = np.where(a.max(1) > 0.004)[0]
        y0 = max(0, int(rows[0]) - 2) if len(rows) else 0
        d = d[y0:]
        col = d[..., :3] / np.maximum(d[..., 3:], 1e-4)
        # ほんの すこし ざらつきを いれて グラデーションの しまを けす
        rng = np.random.default_rng(1)
        col = col + (rng.random(col.shape[:2]) - 0.5)[..., None] / 160
        out = np.concatenate([col, d[..., 3:]], -1)
        out = (np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)
        path = os.path.join(OUT, name + ".webp")
        Image.fromarray(out, "RGBA").save(path, "WEBP", quality=q, alpha_quality=92, method=6)
        with open(path, "rb") as fp:
            tag = hashlib.sha1(fp.read()).hexdigest()[:8]
        return {"src": f"assets/bg/{name}.webp?h={tag}", "y": round(y0 / self.scale, 2), "h": round(out.shape[0] / self.scale, 2), "w": self.W}


def blur_wrap(img, sigma):
    """よこは くりかえし の ぼかし（3回の はこ ぼかし）"""
    r = max(1, int(sigma))
    out = img.astype(np.float32)
    for _ in range(3):
        for axis, mode in ((1, "wrap"), (0, "edge")):
            pad = [(r + 1, r) if i == axis else (0, 0) for i in range(out.ndim)]
            c = np.cumsum(np.pad(out, pad, mode=mode), axis=axis, dtype=np.float64)
            n = out.shape[axis]
            hi = np.take(c, np.arange(2 * r + 1, 2 * r + 1 + n), axis=axis)
            lo = np.take(c, np.arange(0, n), axis=axis)
            out = ((hi - lo) / (2 * r + 1)).astype(np.float32)
    return out


# ---------------------------------------------------------------- ちけい（高さデータに 光を あてる）
def terrain(L, height, base_far, base_near, color_fn, steps=420, alpha=1.0):
    """height(x, z) → 高さ。z=0 が おく、1 が てまえ。てまえから ぬって かくれた ところは ぬらない"""
    ymin = np.full(L.w, L.h, np.int32)
    zmap = np.full((L.h, L.w), -1.0, np.float32)
    rows = np.arange(L.h, dtype=np.int32)[:, None]
    for i in range(steps, -1, -1):
        z = i / steps
        hh = height(L.X, np.full_like(L.X, z))
        y = np.clip(((lerp(base_far, base_near, z) - hh) * L.s).astype(np.int32), 0, L.h)
        lo = y < ymin
        if not lo.any():
            continue
        top = int(y[lo].min())
        bot = int(ymin[lo].max())
        m = (rows[top:bot] >= y[None, :]) & (rows[top:bot] < ymin[None, :])
        zmap[top:bot][m] = z
        ymin = np.minimum(ymin, y)
    ys, xs = np.nonzero(zmap >= 0)
    z = zmap[ys, xs]
    x = L.X[xs]
    sy = L.Y[ys]
    e = 3.0
    ez = 0.006
    h0 = height(x, z)
    dx = (height(x + e, z) - height(x - e, z)) / (2 * e)
    dz = (height(x, np.clip(z + ez, 0, 1)) - height(x, np.clip(z - ez, 0, 1))) / (2 * ez * 300)
    n = np.stack([-dx, np.ones_like(dx), -dz], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    col = color_fn(x, sy, z, h0, n)
    full = np.zeros((L.h, L.w, 3), np.float32)
    full[ys, xs] = col
    a = (zmap >= 0).astype(np.float32) * alpha
    # いちばん 下まで うめる
    L.over(full, a)


def lit(n, light=(0.62, 0.55, 0.56)):
    l = np.array(light, np.float32)
    l /= np.linalg.norm(l)
    return np.clip((n * l).sum(-1), 0, 1)


# ---------------------------------------------------------------- 木などの 部品
SPR = 4  # ろんり 1px = 4px で かいて おく


def sprite(w, h):
    im = Image.new("RGBA", (int(w * SPR), int(h * SPR)), (0, 0, 0, 0))
    return im, ImageDraw.Draw(im)


def c255(c, a=1.0):
    return tuple(int(np.clip(v, 0, 1) * 255) for v in c) + (int(a * 255),)


def pal(cols):
    xs = np.linspace(0, 1, len(cols))
    cs = np.stack([rgb(c) for c in cols])
    return lambda t: np.array([np.interp(t, xs, cs[:, i]) for i in range(3)])


def leaves(d, rng, cx, cy, rx, ry, colors, n_clumps=26, leaf=2.4, light=(0.55, -0.75)):
    """は の かたまりを かさねる（右上が あかるい）"""
    p = pal(colors)
    clumps = []
    for _ in range(n_clumps):
        a, r = rng.random() * 6.283, math.sqrt(rng.random()) * 0.78
        clumps.append((cx + math.cos(a) * r * rx, cy + math.sin(a) * r * ry, (0.24 + rng.random() * 0.16) * min(rx, ry) + 3))
    clumps.sort(key=lambda c: c[1] * -light[1] * -1 + c[0] * light[0])
    for x, y, r in clumps:
        glob = ((x - cx) / rx * light[0] + (y - cy) / ry * light[1])
        d.ellipse([(x - r * 0.85) * SPR, (y - r * 0.8) * SPR, (x + r * 0.85) * SPR, (y + r * 0.9) * SPR], fill=c255(p(np.clip(0.2 + glob * 0.2, 0, 1))))
        for _ in range(int(r * r * 3.2 / (leaf * leaf)) + 14):
            a, rr = rng.random() * 6.283, math.sqrt(rng.random())
            lx, ly = x + math.cos(a) * rr * r * 1.08, y + math.sin(a) * rr * r * 1.04
            t = 0.44 + glob * 0.3 + (math.cos(a) * light[0] + math.sin(a) * light[1]) * rr * 0.34 + (rng.random() - 0.5) * 0.22
            ang = rng.random() * 3.14
            u = (math.cos(ang) * leaf, math.sin(ang) * leaf)
            v = (-u[1] * 0.5, u[0] * 0.5)
            d.polygon([((lx + u[0]) * SPR, (ly + u[1]) * SPR), ((lx + v[0]) * SPR, (ly + v[1]) * SPR),
                       ((lx - u[0]) * SPR, (ly - u[1]) * SPR), ((lx - v[0]) * SPR, (ly - v[1]) * SPR)], fill=c255(p(np.clip(t, 0, 1))))


def broadleaf(seed, size, colors, trunk="#6b4630"):
    rng = np.random.default_rng(seed)
    w, h = size * 1.3, size * 1.55
    im, d = sprite(w, h)
    cx, base = w / 2, h - 2
    tc = rgb(trunk)
    d.polygon([((cx - size * 0.085) * SPR, base * SPR), ((cx - size * 0.04) * SPR, (base - size * 0.7) * SPR),
               ((cx + size * 0.04) * SPR, (base - size * 0.7) * SPR), ((cx + size * 0.085) * SPR, base * SPR)], fill=c255(tc))
    for sx in (-1, 1):
        d.line([(cx * SPR, (base - size * 0.45) * SPR), ((cx + sx * size * 0.24) * SPR, (base - size * 0.78) * SPR)], fill=c255(tc), width=int(size * 0.045 * SPR))
    d.line([((cx + size * 0.022) * SPR, base * SPR), ((cx + size * 0.012) * SPR, (base - size * 0.66) * SPR)], fill=c255(tc * 1.4), width=max(1, int(size * 0.025 * SPR)))
    leaves(d, rng, cx, base - size * 0.95, size * 0.56, size * 0.48, colors, n_clumps=30, leaf=max(1.3, size * 0.028))
    return im, cx * SPR, base * SPR


def bush(seed, size, colors, flowers=()):
    rng = np.random.default_rng(seed)
    w, h = size * 1.5, size * 0.9
    im, d = sprite(w, h)
    cx, base = w / 2, h - 1
    leaves(d, rng, cx, base - size * 0.3, size * 0.62, size * 0.34, colors, n_clumps=16, leaf=max(1.2, size * 0.035))
    for _ in range(len(flowers) * 9):
        a, r = rng.random() * 6.283, math.sqrt(rng.random())
        x, y = cx + math.cos(a) * r * size * 0.6, base - size * 0.34 + math.sin(a) * r * size * 0.26
        c = c255(rgb(flowers[int(rng.integers(len(flowers)))]))
        d.ellipse([(x - 2) * SPR, (y - 1.7) * SPR, (x + 2) * SPR, (y + 1.7) * SPR], fill=c)
    return im, cx * SPR, base * SPR


def pine(seed, size, colors, snow=None, snow_shade="#b4cbe6", trunk="#3c2c28"):
    rng = np.random.default_rng(seed)
    w, h = size * 0.82, size * 1.08
    im, d = sprite(w, h)
    cx, base = w / 2, h - 2
    p = pal(colors)
    d.rectangle([(cx - size * 0.028) * SPR, (base - size * 0.2) * SPR, (cx + size * 0.028) * SPR, base * SPR], fill=c255(rgb(trunk)))
    tiers = 9
    for i in range(tiers):
        t = i / (tiers - 1)
        y = base - size * (0.1 + 0.82 * t)
        half = size * (0.38 * (1 - t) + 0.055) * (0.9 + rng.random() * 0.2)
        rise = size * 0.14 * (1 - t * 0.4)
        n = int(half * 3.2) + 16
        for k in range(n):
            u = (k / (n - 1)) * 2 - 1 + (rng.random() - 0.5) * 0.08
            x1, y1 = cx + u * half, y + abs(u) * rise * 0.45 + (rng.random() - 0.5) * rise * 0.25
            x0, y0 = cx + u * half * 0.12, y - rise * (0.95 - abs(u) * 0.25)
            tone = 0.42 + u * 0.3 + (rng.random() - 0.5) * 0.35
            d.line([(x0 * SPR, y0 * SPR), (x1 * SPR, y1 * SPR)], fill=c255(p(np.clip(tone, 0, 1))), width=max(2, int(size * 0.018 * SPR)))
        if snow:
            pts_top, pts_bot = [], []
            m = 16
            for k in range(m + 1):
                u = k / m * 2 - 1
                x = cx + u * half * 0.86
                yy = y - rise * (0.92 - abs(u) * 0.95)
                pts_top.append((x * SPR, (yy - size * 0.004) * SPR))
                pts_bot.append((x * SPR, (yy + size * (0.022 + 0.026 * rng.random()) * (1 - abs(u) * 0.55)) * SPR))
            d.polygon(pts_top + pts_bot[::-1], fill=c255(rgb(snow_shade)))
            d.polygon(pts_top[m // 2 - 2:] + [(a, b - size * 0.012 * SPR) for a, b in pts_bot[m // 2 - 2:]][::-1], fill=c255(rgb(snow)))
    if snow:
        d.polygon([(cx * SPR, (base - size * 1.02) * SPR), ((cx - size * 0.05) * SPR, (base - size * 0.92) * SPR), ((cx + size * 0.05) * SPR, (base - size * 0.92) * SPR)], fill=c255(rgb(snow)))
    return im, cx * SPR, base * SPR


def cactus(seed, size, lit_c="#7fbf6a", mid="#3f8a4c", dark="#1f5238"):
    rng = np.random.default_rng(seed)
    w, h = size * 0.9, size * 1.08
    im, d = sprite(w, h)
    cx, base = w / 2, h - 2
    r = size * 0.085
    paths = [[(cx, base), (cx, base - size + r)]]
    for side, at, up in ((-1, 0.4 + rng.random() * 0.1, 0.28), (1, 0.52 + rng.random() * 0.12, 0.24)):
        y = base - size * at
        ex = cx + side * size * 0.25
        paths.append([(cx, y), (ex - side * size * 0.06, y - size * 0.005), (ex, y - size * 0.07), (ex, y - size * up)])
    for path, k in zip(paths, (1.0, 0.72, 0.72)):
        for off, c, wk in ((0.0, dark, 2.0), (0.18, mid, 1.5), (0.42, lit_c, 0.62)):
            q = [((x + off * r * k) * SPR, y * SPR) for x, y in path]
            d.line(q, fill=c255(rgb(c)), width=max(1, int(r * k * wk * SPR)), joint="curve")
            rr = r * k * wk / 2
            for x, y in (q[0], q[-1]):
                d.ellipse([x - rr * SPR, y - rr * SPR, x + rr * SPR, y + rr * SPR], fill=c255(rgb(c)))
        for off in (-0.45, 0.02, 0.5):
            q = [((x + off * r * k) * SPR, y * SPR) for x, y in path]
            d.line(q, fill=c255(rgb(dark), 0.55), width=max(1, int(size * 0.008 * SPR)), joint="curve")
    return im, cx * SPR, base * SPR


def jag(rng, x0, y0, x1, y1, n, amp):
    """ぎざぎざの 線"""
    t = np.linspace(0, 1, n)
    o = np.cumsum(rng.standard_normal(n))
    o -= np.linspace(o[0], o[-1], n)
    o *= amp / max(1e-3, np.abs(o).max())
    return list(zip(x0 + (x1 - x0) * t + o * 0.6, y0 + (y1 - y0) * t + o * 0.4))


# ---------------------------------------------------------------- くも
def cloud(path, w, h, seed, light, base, shade, puffs=11, streak=False, alpha=1.0, under=None):
    s = 1.5
    ww, hh = int(w * s), int(h * s)
    X, Y = np.meshgrid((np.arange(ww) + 0.5) / s, (np.arange(hh) + 0.5) / s)
    rng = np.random.default_rng(seed)
    dens = np.zeros((hh, ww), np.float32)

    def noise(x, y, cell, sd, octv=5, aspect=1.0):
        total, amp, norm = 0, 1.0, 0.0
        for o in range(octv):
            k = 2 ** o
            total = total + amp * vnoise(x / cell * k, y / (cell * aspect) * k, 4096, sd + o * 7)
            norm += amp
            amp *= 0.55
        return total / norm

    def density(ox, oy):
        wx = X + ox + (noise(X + ox, Y + oy, 46, seed + 1) - 0.5) * (70 if streak else 46)
        wy = Y + oy + (noise(X + ox, Y + oy, 46, seed + 2) - 0.5) * (18 if streak else 46)
        d = np.zeros((hh, ww), np.float32)
        for px, py, rx, ry in blobs:
            q = 1 - ((wx - px) / rx) ** 2 - ((wy - py) / ry) ** 2
            d = np.maximum(d, np.clip(q, 0, 1))
        return d

    blobs = []
    for i in range(puffs):
        t = i / (puffs - 1)
        bulge = math.sin(t * math.pi)
        if streak:
            blobs.append((w * (0.16 + 0.68 * t) + rng.uniform(-18, 18), h * 0.5 + rng.uniform(-h * 0.2, h * 0.2), w * rng.uniform(0.1, 0.2), h * rng.uniform(0.07, 0.15)))
        else:
            r = h * (0.16 + bulge * 0.2 + rng.uniform(0, 0.08))
            blobs.append((w * (0.17 + 0.66 * t) + rng.uniform(-8, 8), h * 0.68 - bulge * h * 0.22 - rng.uniform(0, h * 0.08), r * 1.15, r))
    dens = density(0, 0)
    detail = noise(X, Y, 22, seed + 3, aspect=0.35 if streak else 1.0)
    body = smooth(0.02, 0.3 if not streak else 0.75, dens + (detail - 0.55) * (0.5 if streak else 0.3))
    if not streak:
        body *= smooth(h * 0.86, h * 0.7, Y)  # そこは たいら
    toward = density(9, -16) if not streak else density(0, 16)
    shadow = np.clip(toward * 1.25 + (detail - 0.5) * 0.35, 0, 1)
    height = np.clip((Y - h * 0.3) / (h * 0.5), 0, 1)
    col = lerp(rgb(light)[None, None, :], rgb(base)[None, None, :], smooth(0.1, 0.75, shadow)[..., None])
    col = lerp(col, rgb(shade)[None, None, :], (smooth(0.15, 1.0, height) * (0.35 + 0.65 * shadow))[..., None])
    if under:
        col = lerp(col, rgb(under)[None, None, :], (smooth(0.35, 0.75, Y / h) * 0.85)[..., None])
    edge = np.minimum(1, np.minimum(np.minimum(X, w - X), np.minimum(Y, h - Y)) / 8)
    a = body * alpha * np.clip(edge, 0, 1)
    out = (np.clip(np.concatenate([col, a[..., None]], -1), 0, 1) * 255 + 0.5).astype(np.uint8)
    Image.fromarray(out.astype(np.uint8), "RGBA").save(os.path.join(OUT, path + ".webp"), "WEBP", quality=88, alpha_quality=92, method=6)
    with open(os.path.join(OUT, path + ".webp"), "rb") as fp:
        tag = hashlib.sha1(fp.read()).hexdigest()[:8]
    return {"src": f"assets/bg/{path}.webp?h={tag}", "w": w, "h": h}


# ---------------------------------------------------------------- 星空
def starfield(name, seed, nebula, band, count=1500, w=1600, h=560):
    L = Layer(1.0, h=h, w=w)
    X, Y = L.grid()
    k = W / w  # fbm は 1920 で くりかえすので よこを あわせる
    # 天の川
    center = 180 + np.sin(X / w * 2 * np.pi) * 90
    d = np.exp(-((Y - center) / 95) ** 2)
    n = fbm(X * k, Y, 9, seed, 6, 0.6)
    dust = fbm(X * k, Y, 14, seed + 5, 5, 0.6)
    a = np.clip(d * smooth(0.36, 0.78, n) * 1.25, 0, 1) * (1 - smooth(0.5, 0.75, dust) * 0.7) * band
    col = ramp(n, [(0, nebula[0]), (0.55, nebula[1]), (1, nebula[2])])
    L.over(col, a.astype(np.float32))
    cloudy = smooth(0.52, 0.85, fbm(X * k, Y, 4, seed + 9, 5)) * smooth(h, h * 0.35, Y)
    L.over(rgb(nebula[0]), (cloudy * 0.28).astype(np.float32))
    rng = np.random.default_rng(seed)
    for i in range(count):
        x = rng.random() * w
        if i % 3 == 0:
            y = 180 + math.sin(x / w * 2 * math.pi) * 90 + rng.standard_normal() * 55
        else:
            y = (rng.random() ** 1.35) * h
        if not 3 < y < h - 6:
            continue
        m = rng.random() ** 3
        c = ("#ffffff", "#cfe0ff", "#fff0d0", "#ffd8ee")[int(rng.integers(4))]
        L.ellipse(x, y, 0.45 + m, 0.45 + m, c, 0.22 + rng.random() * 0.45, n=10)
        if m > 0.85:
            L.glow(x, y, 4 + m * 7, c, 0.35)
    fade = np.clip((h - L.Y) / 120, 0, 1)[:, None, None]
    L.a *= fade.astype(np.float32)
    info = L.save(name, q=90)
    return info


# ================================================================ あさの くさはら
def meadow():
    out = {"layers": []}
    haze = "#d8f2fa"

    # 0: とおくの 山なみ
    L = Layer(1.0)

    def h0(x, z):
        warp = (fbm(x, z * 700, 6, 3) - 0.5) * 150
        r = ridged(x + warp, z * 620 + warp * 0.5, 4, 11)
        env = 0.28 + 0.72 * smooth(0.28, 0.8, fbm(x, z * 120, 4, 23, 3))
        return (r ** 1.35) * env * np.sin(np.pi * np.clip(z * 0.92 + 0.04, 0, 1)) ** 0.8 * 420

    def c0(x, y, z, hh, n):
        d = lit(n)
        rock = ramp(d, [(0, "#5570a8"), (0.45, "#7d9bc8"), (0.75, "#a9c6e2"), (1, "#d8e8f4")])
        green = ramp(d, [(0, "#4c7f98"), (0.6, "#77aeb4"), (1, "#bfe0c8")])
        tex = fbm(x, y * 2.2, 60, 41, 4)
        col = lerp(rock, green, smooth(150, 60, hh + (tex - 0.5) * 70)[:, None])
        snow = smooth(178, 215, hh + (tex - 0.5) * 95) * smooth(0.35, 0.62, n[:, 1] + (tex - 0.5) * 0.5)
        snowc = ramp(d, [(0, "#a9c1e6"), (0.55, "#e2eefc"), (1, "#ffffff")])
        col = lerp(col, snowc, snow[:, None])
        col = col * (0.93 + 0.14 * tex[:, None])
        fogv = np.clip((1 - z) * 0.34 + smooth(190, 0, hh) * 0.6, 0, 0.88)
        return lerp(col, rgb(haze), fogv[:, None])

    terrain(L, h0, 420, 560, c0)
    L.fog(haze, 430, 600, 0.0, 0.85)
    out["layers"].append(L.save("meadow_0"))

    # 1: 森の 山
    L = Layer(1.0)

    def h1(x, z):
        warp = (fbm(x, z * 500, 8, 5) - 0.5) * 100
        r = fbm(x + warp, z * 520, 5, 51, 5, 0.52)
        hill = smooth(0.3, 0.75, r) * 190 * np.sin(np.pi * np.clip(z * 0.9 + 0.05, 0, 1)) ** 0.7
        canopy = ridged(x, z * 1300, 120, 57, 3) * 7
        return hill + canopy

    def c1(x, y, z, hh, n):
        d = lit(n, (0.5, 0.75, 0.45))
        tex = fbm(x, y * 1.4, 160, 61, 3)
        big = fbm(x, z * 600, 12, 63, 4)
        col = ramp(np.clip(d * 1.05 + (tex - 0.5) * 0.85, 0, 1), [(0, "#2f6472"), (0.45, "#438a78"), (0.75, "#69ae78"), (1, "#a8d488")])
        meadowc = ramp(d, [(0, "#6faa78"), (1, "#c4e696")])
        col = lerp(col, meadowc, (smooth(0.56, 0.64, big) * 0.85)[:, None])
        fogv = np.clip((1 - z) * 0.3 + smooth(80, 0, hh) * 0.45 + 0.2, 0, 0.85)
        return lerp(col, rgb("#c4e8f4"), fogv[:, None])

    terrain(L, h1, 500, 590, c1)
    L.fog(haze, 500, 620, 0.0, 0.65)
    out["layers"].append(L.save("meadow_1"))

    # 2: 丘・はたけ・村
    L = Layer(1.25)

    def h2(x, z):
        r = fbm(x, z * 460, 4, 71, 3)
        return (smooth(0.25, 0.75, r) * 74 + 4) * np.sin(np.pi * np.clip(z * 0.86 + 0.08, 0, 1))

    def c2(x, y, z, hh, n):
        d = lit(n, (0.55, 0.7, 0.45))
        warp = fbm(x, z * 900, 10, 73, 3)
        cell = np.floor((x + warp * 180) / 120).astype(np.int64) % 16
        band = np.floor(z * 9 + warp * 3).astype(np.int64)
        kind = (_hash(cell, band + 50, 5) * 6).astype(int)
        pals = np.stack([rgb(c) for c in ("#8fd05c", "#a9dc62", "#d9e06c", "#7cc25a", "#bfe475", "#98d468")])
        col = pals[kind]
        rows = 0.5 + 0.5 * np.sin(x * (2 * np.pi * 67 / W) + z * 200 * np.where(kind % 2 == 0, 1, -1))
        col = col * (0.95 + 0.07 * rows[:, None])
        col = col * lerp(0.72, 1.14, d)[:, None] * (0.94 + 0.12 * fbm(x, y * 2, 240, 77, 3)[:, None])
        fogv = np.clip((1 - z) * 0.35 + 0.06, 0, 0.6)
        return lerp(col, rgb("#c8ecf0"), fogv[:, None])

    terrain(L, h2, 528, 590, c2)

    def top2(x, z):
        return float(lerp(528, 590, z) - h2(np.array([x], np.float32), np.array([z], np.float32))[0])

    greens = ["#24604a", "#38824c", "#5aa852", "#8ccc5c", "#c2e878"]
    trees = [broadleaf(100 + i, 40, greens) for i in range(5)]
    rng = np.random.default_rng(8)
    spots = []
    for _ in range(46):
        x, z = rng.random() * W, rng.random() * 0.6 + 0.12
        for k in range(int(rng.integers(1, 6))):
            spots.append((z + rng.random() * 0.03, x + k * 13 + rng.random() * 8))
    for z, x in sorted(spots):
        L.stamp(trees[int(rng.integers(5))], x, top2(x, z) + 3, 0.34 + z * 0.55 + rng.random() * 0.12, "#c8ecf0", (1 - z) * 0.35)

    def house(x, y, s, roof):
        L.ellipse(x, y, s * 0.8, s * 0.12, "#2f6a40", 0.4, blur=2)
        L.rect(x - s * 0.5, y - s * 0.55, s * 0.62, s * 0.55, "#fff2da")
        L.rect(x + s * 0.12, y - s * 0.55, s * 0.4, s * 0.55, "#d9c3a4")
        L.poly([(x - s * 0.6, y - s * 0.52), (x - s * 0.19, y - s * 0.96), (x + s * 0.22, y - s * 0.52)], "#fff2da")
        L.poly([(x - s * 0.62, y - s * 0.5), (x - s * 0.19, y - s * 0.97), (x + s * 0.2, y - s * 0.97), (x + s * 0.62, y - s * 0.5), (x + s * 0.22, y - s * 0.5), (x - s * 0.19, y - s * 0.9)], roof)
        L.poly([(x - s * 0.17, y - s * 0.95), (x + s * 0.2, y - s * 0.97), (x + s * 0.62, y - s * 0.5), (x + s * 0.22, y - s * 0.5)], rgb(roof) * 0.82)
        for wx in (-0.38, -0.1, 0.24):
            L.rect(x + s * wx, y - s * 0.38, s * 0.14, s * 0.15, "#6c8fb8")
            L.rect(x + s * wx, y - s * 0.38, s * 0.14, s * 0.04, "#ffffff", 0.7)

    roofs = ["#e2604a", "#d8744a", "#c9503f", "#4f86c6"]
    for vx, vz in ((260, 0.52), (1010, 0.42), (1540, 0.62)):
        for k in range(4):
            x = vx + k * 34 + rng.random() * 12
            z = vz + (k % 2) * 0.05
            house(x, top2(x, z) + 4, 22 + z * 14, roofs[int(rng.integers(4))])
            L.stamp(trees[k], x + 19, top2(x + 19, z + 0.03) + 6, 0.55)
    # ふうしゃ
    for x, z in ((650, 0.5), (1780, 0.4)):
        y, s = top2(x, z) + 4, 62
        L.poly([(x - 13, y), (x - 7, y - s), (x + 7, y - s), (x + 13, y)], "#f6ecdc")
        L.poly([(x + 2, y), (x + 1, y - s), (x + 7, y - s), (x + 13, y)], "#cdb99c")
        L.poly([(x - 11, y - s), (x, y - s - 17), (x + 11, y - s)], "#cf4a3c")
        for k in range(4):
            a = 0.45 + k * math.pi / 2
            u, v = (math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))
            hub = (x, y - s + 3)
            q = [(hub[0] + u[0] * t + v[0] * o, hub[1] + u[1] * t + v[1] * o) for t, o in ((8, 1), (42, 1), (42, 11), (8, 9))]
            L.poly(q, "#fffaf0", 0.92)
            L.poly([hub, (hub[0] + u[0] * 44, hub[1] + u[1] * 44)], "#8a6a52", width=2)
        L.ellipse(x, y - s + 3, 3.5, 3.5, "#6a4a38")
    L.fog(haze, 540, 640, 0.0, 0.4)
    out["layers"].append(L.save("meadow_2"))

    # 3: てまえの 野原・大きな木
    L = Layer(1.25)

    def yg(x):
        return 578 - fbm(x, np.zeros_like(x), 5, 81, 3) * 44

    xs = np.arange(0, W + 1, 4, np.float32)
    pts = list(zip(xs, yg(xs)))

    def grass_col(X, Y):
        base = ramp(np.clip((Y - 540) / 120, 0, 1), [(0, "#96d35a"), (0.35, "#6cb84a"), (1, "#3f8a3e")])
        n = fbm(X, Y * 2.5, 30, 83, 4)
        return base * (0.86 + 0.3 * n[..., None])

    rng = np.random.default_rng(18)
    big = [broadleaf(200 + i, 130, ["#1f5540", "#2f7444", "#4a9a48", "#74bd4e", "#b4e066"]) for i in range(3)]
    mid = [broadleaf(230 + i, 90, ["#245c42", "#357c46", "#54a24a", "#82c652", "#c0e670"]) for i in range(2)]
    for x, k, sc in ((150, 0, 1.0), (232, None, 0.82), (610, 1, 0.9), (905, None, 1.0), (990, 2, 1.1), (1370, 0, 0.95), (1438, None, 0.7), (1760, 2, 0.86)):
        sp = big[k] if k is not None else mid[int(rng.integers(2))]
        y = float(yg(np.array([x], np.float32))[0]) + 8
        L.ellipse(x + 10, y - 4, 58 * sc, 9 * sc, "#2a6a38", 0.45, blur=4)
        L.stamp(sp, x, y, sc, flip=bool(rng.integers(2)))
    bushes = [bush(300 + i, 54, ["#1f5a40", "#327a42", "#4f9e46", "#7cc250", "#b8e068"], ("#ffffff", "#ffd1e6") if i % 2 else ()) for i in range(4)]
    for _ in range(26):
        x = rng.random() * W
        y = float(yg(np.array([x], np.float32))[0]) + 10
        L.stamp(bushes[int(rng.integers(4))], x, y, 0.55 + rng.random() * 0.55)
    L.fog(haze, 390, 600, 0.26, 0.14)
    L.shade_poly(pts + [(W + 4, H), (-4, H)], grass_col)
    # くさ と はな
    for _ in range(2600):
        x = rng.random() * W
        y = float(yg(np.array([x], np.float32))[0]) + rng.random() ** 2 * 40 + 1
        hh = 5 + rng.random() * 11
        lean = rng.uniform(-5, 5)
        c = ("#a8e066", "#7cc650", "#c2ee7a", "#5aa844")[int(rng.integers(4))]
        L.poly([(x - 1.6, y + 2), (x + lean, y - hh), (x + 1.6, y + 2)], c)
    for _ in range(90):
        x0 = rng.random() * W
        c = ("#ffffff", "#ffe45c", "#ff8fb8", "#c8a8ff")[int(rng.integers(4))]
        for _ in range(int(rng.integers(3, 9))):
            x = x0 + rng.uniform(-26, 26)
            y = float(yg(np.array([x], np.float32))[0]) + rng.uniform(-2, 16)
            L.ellipse(x, y, 2.6, 2.2, c, n=10)
            L.ellipse(x, y, 0.9, 0.8, "#e89a28", n=8)
    # 木の さく
    for x0, n in ((380, 6), (1120, 7)):
        for i in range(n):
            x = x0 + i * 30
            y = float(yg(np.array([x], np.float32))[0]) + 6
            L.rect(x, y - 30, 6, 32, "#c99a64")
            L.rect(x + 4, y - 30, 2, 32, "#8c6238")
            L.poly([(x, y - 30), (x + 3, y - 35), (x + 6, y - 30)], "#d9ac74")
            if i:
                py = float(yg(np.array([x - 30], np.float32))[0]) + 6
                for off in (-23, -12):
                    L.poly([(x - 27, py + off), (x + 3, y + off)], "#b98a56", width=4)
    out["layers"].append(L.save("meadow_3"))

    out["clouds"] = [cloud(f"meadow_cloud{i}", 420, 200, 400 + i * 13, "#ffffff", "#eef7fd", "#b4d6f0", puffs=9 + i % 3) for i in range(4)]
    return out


# ================================================================ ゆうやけ さばく
def mesa_layer(name, scale, base_far, base_near, amp, cells, seed, fog_c, fog_far, stops):
    L = Layer(scale)

    def hf(x, z):
        warp = (fbm(x, z * 800, 24, seed + 1, 4) - 0.5) * 90
        f = fbm(x + warp, z * 520 + warp * 0.6, cells, seed, 4, 0.45)
        t = smooth(0.54, 0.585, f) * 0.62 + smooth(0.64, 0.665, f) * 0.38
        talus = smooth(0.42, 0.56, f) * 0.22
        gully = ridged(x, z * 900, 70, seed + 7, 3) * 9
        env = smooth(0.0, 0.25, z) * smooth(1.0, 0.7, z)
        return (t * 0.82 + talus) * amp * env + gully * (t + talus) * env

    def cf(x, y, z, hh, n):
        d = lit(n, (0.85, 0.3, 0.42))
        col = ramp(d, stops)
        warp = fbm(x, z * 300, 20, seed + 9, 4)
        strata = fbm(np.zeros_like(x), hh * 9 + warp * 30, 24, seed + 11, 3)
        col = col * (0.72 + 0.56 * strata[:, None])
        col = col * (0.9 + 0.2 * fbm(x * 1.0, y * 0.35, 200, seed + 13, 3)[:, None])
        fogv = np.clip((1 - z) * fog_far + smooth(amp * 0.45, 0, hh) * 0.55, 0, 0.88)
        return lerp(col, rgb(fog_c), fogv[:, None])

    terrain(L, hf, base_far, base_near, cf)
    return L


def desert():
    out = {"layers": []}

    # 0: テーブルマウンテン
    L = mesa_layer("desert_0", 1.0, 440, 560, 250, 7, 101, "#f08c84", 0.5, [(0, "#54306a"), (0.4, "#8a4676"), (0.75, "#d4706c"), (1, "#ffb482")])
    L.fog("#ffa27e", 450, 590, 0.0, 0.8)
    out["layers"].append(L.save("desert_0"))

    # 1: ピラミッド
    L = Layer(1.0)

    def pyramid(cx, by, s, fogv):
        ty = by - s * 0.78
        ridge = (cx + s * 0.22, by + s * 0.05)
        litc = lerp(rgb("#ffb470"), rgb("#f4948a"), fogv)
        shd = lerp(rgb("#8a3e62"), rgb("#d4707e"), fogv)
        left = [(cx - s, by), (cx, ty), ridge]
        right = [(cx, ty), (cx + s * 0.92, by), ridge]
        L.shade_poly(left, lambda X, Y: lerp(shd, shd * 0.82 + rgb("#3a1840") * 0.18, smooth(ty, by, Y)[..., None]) * (0.92 + 0.16 * fbm(X, Y * 3, 300, 7, 3)[..., None]))
        L.shade_poly(right, lambda X, Y: lerp(np.clip(litc * 1.08, 0, 1), litc * 0.86, smooth(ty, by, Y)[..., None]) * (0.92 + 0.16 * fbm(X, Y * 3, 300, 9, 3)[..., None]))
        courses = int(s / 6.5)
        for i in range(1, courses):
            t = i / courses
            yy = lerp(ty, by, t)
            a = (cx - s * t, yy)
            b = (lerp(cx, ridge[0], t), lerp(ty, ridge[1], t))
            c = (cx + s * 0.92 * t, yy)
            L.poly([a, b], "#3a1438", 0.22 * (1 - fogv), width=1.1)
            L.poly([b, c], "#8a3a40", 0.3 * (1 - fogv), width=1.1)
        L.poly([(cx, ty), ridge], "#ffe0b0", 0.7 * (1 - fogv), width=1.6)

    pyramid(360, 540, 150, 0.12)
    pyramid(520, 546, 92, 0.32)
    pyramid(225, 548, 66, 0.4)
    pyramid(1240, 548, 205, 0.04)
    pyramid(1465, 552, 118, 0.26)

    def h1(x, z):
        warp = (fbm(x, z * 400, 6, 121) - 0.5) * 200
        f = fbm(x + warp, z * 700, 6, 123, 3)
        crest = 1 - np.abs(2 * f - 1)
        return crest ** 2.2 * 34 * smooth(0, 0.3, z)

    def c1(x, y, z, hh, n):
        d = lit(n, (0.9, 0.32, 0.25))
        col = ramp(d, [(0, "#8e4466"), (0.35, "#c66668"), (0.6, "#ea8a66"), (1, "#ffc486")])
        col = col * (0.95 + 0.1 * fbm(x, y * 3, 260, 125, 3)[:, None])
        return lerp(col, rgb("#f89a80"), np.clip((1 - z) * 0.55, 0, 0.7)[:, None])

    terrain(L, h1, 532, 610, c1)
    out["layers"].append(L.save("desert_1"))

    # 2: すなの おか・らくだ
    L = Layer(1.25)

    def h2(x, z):
        warp = (fbm(x, z * 300, 5, 131) - 0.5) * 240
        f = fbm(x + warp, z * 560, 4, 133, 3)
        crest = 1 - np.abs(2 * f - 1)
        return crest ** 2.6 * 62 * np.sin(np.pi * np.clip(z * 0.85 + 0.08, 0, 1))

    def c2(x, y, z, hh, n):
        d = lit(n, (0.9, 0.34, 0.2))
        col = ramp(d, [(0, "#7c3650"), (0.3, "#b25650"), (0.55, "#dd7e4e"), (0.8, "#f6a45e"), (1, "#ffd08a")])
        wob = fbm(x, z * 700, 30, 135, 3)
        ripple = np.sin((z * 210 + wob * 16) * 2.4 + x * (2 * np.pi * 9 / W))
        col = col * (1 + 0.075 * ripple[:, None]) * (0.95 + 0.1 * fbm(x, y * 4, 420, 137, 2)[:, None])
        return lerp(col, rgb("#f4a07a"), np.clip((1 - z) * 0.4, 0, 0.5)[:, None])

    terrain(L, h2, 542, 610, c2)

    def top2(x, z):
        return float(lerp(542, 610, z) - h2(np.array([x], np.float32), np.array([z], np.float32))[0])

    # らくだの れつ（かげえ）
    def camel(x, y, s, c="#5a2240"):
        def P(pts, **kw):
            L.poly([(x + a * s, y + b * s) for a, b in pts], c, **kw)
        for lx, sw in ((-9, -3), (-5, 2), (7, -2), (11, 3)):
            P([(lx, -13), (lx + sw * 0.4, -7), (lx + sw, 0)], width=2.1 * s)
        L.ellipse(x, y - 17 * s, 14 * s, 6.5 * s, c)
        L.ellipse(x - 4 * s, y - 22 * s, 5.5 * s, 6 * s, c)
        L.ellipse(x + 5 * s, y - 21.5 * s, 4.8 * s, 5 * s, c)
        P([(10, -17), (18, -19), (20, -29), (23, -31)], width=3.6 * s)
        L.ellipse(x + 24.5 * s, y - 31 * s, 4 * s, 2.6 * s, c)
        P([(-13, -18), (-17, -10)], width=1.3 * s)

    for i, x in enumerate((760, 815, 868)):
        camel(x, top2(x, 0.2) + 2, 0.78 - (i == 1) * 0.06)
    small = [cactus(150 + i, 46, "#7aae62", "#3f7a4a", "#2a4e40") for i in range(4)]
    rng = np.random.default_rng(31)
    spots = [(rng.random() * 0.5 + 0.3, rng.random() * W) for _ in range(20)]
    for z, x in sorted(spots):
        y = top2(x, z) + 3
        L.ellipse(x - 10, y, 14, 2.4, "#6a2a3a", 0.4, blur=1.5)
        L.stamp(small[int(rng.integers(4))], x, y, 0.45 + z * 0.55, "#f4a07a", 0.2)
    out["layers"].append(L.save("desert_2"))

    # 3: てまえの 岩と サボテン
    L = Layer(1.25)
    rng = np.random.default_rng(41)

    def rock_tower(cx, by, w, h, sd):
        r = np.random.default_rng(sd)
        n = 9
        ys = np.linspace(by + 20, by - h, n)
        half = [w * (1.25 if i == 0 else 1.0 - 0.45 * (i / (n - 1)) + r.uniform(-0.12, 0.12)) for i in range(n)]
        cap = half[-1]
        left, right = [], []
        for i in range(n):
            left.append((cx - half[i] + r.uniform(-3, 3), ys[i]))
            right.append((cx + half[i] * 0.95 + r.uniform(-3, 3), ys[i]))
        pts = []
        for a, b in zip(left, left[1:]):
            pts += jag(r, a[0], a[1], b[0], b[1], 7, 3.5)[:-1]
        pts += jag(r, left[-1][0], by - h, cx + cap * 0.95, by - h - r.uniform(2, 12), 12, 5)
        for a, b in zip(right[::-1], right[::-1][1:]):
            pts += jag(r, a[0], a[1], b[0], b[1], 7, 3.5)[1:]

        def col(X, Y):
            u = (X - cx) / w
            face = fbm(X * 1.0, Y * 0.28, 90, sd, 4)
            u = u + (face - 0.5) * 1.5
            c = ramp(np.clip(u * 0.5 + 0.5, 0, 1), [(0, "#4e1c36"), (0.42, "#7c2e3a"), (0.6, "#b8503c"), (0.85, "#e47c48"), (1, "#ffb066")])
            strata = fbm(np.zeros_like(X), Y * 6 + fbm(X, Y, 40, sd + 1, 3) * 90, 28, sd + 2, 3)
            c = c * (0.7 + 0.62 * strata[..., None])
            c = c * (0.86 + 0.28 * fbm(X, Y, 260, sd + 3, 3)[..., None])
            return np.clip(c, 0, 1)

        L.shade_poly(pts, col)
        for _ in range(int(h / 22)):
            x = cx + r.uniform(-0.6, 0.6) * w
            y = by - r.uniform(0.05, 0.92) * h
            L.poly(jag(r, x, y, x + r.uniform(-6, 6), y + r.uniform(18, 52), 9, 4), "#4a1830", 0.55, width=1.8)

    for cx, w, h, sd in ((250, 46, 190, 11), (316, 26, 96, 12), (900, 60, 130, 13), (1330, 38, 236, 14), (1392, 24, 120, 15), (1770, 52, 100, 16)):
        rock_tower(cx, 560, w, h, sd)

    def yg(x):
        return 584 - fbm(x, np.zeros_like(x), 5, 171, 3) * 40

    xs = np.arange(0, W + 1, 4, np.float32)
    pts = list(zip(xs, yg(xs)))

    def sand(X, Y):
        c = ramp(np.clip((Y - 545) / 110, 0, 1), [(0, "#f0a25c"), (0.4, "#cc7646"), (1, "#8a3e38")])
        ripple = np.sin(Y * 0.55 + fbm(X, Y, 30, 173, 3) * 12 + X * (2 * np.pi * 6 / W))
        return np.clip(c * (1 + 0.07 * ripple[..., None]) * (0.9 + 0.2 * fbm(X, Y * 2, 200, 175, 3)[..., None]), 0, 1)

    bigc = [cactus(60 + i, 138, "#86b866", "#3c7a48", "#1f4638") for i in range(3)]
    for x, sc in ((110, 1.0), (455, 0.72), (640, 0.55), (1070, 1.1), (1140, 0.6), (1560, 0.82), (1860, 0.5)):
        y = float(yg(np.array([x], np.float32))[0]) + 8
        L.ellipse(x - 30 * sc, y - 3, 44 * sc, 6 * sc, "#5a1e30", 0.45, blur=3)
        L.stamp(bigc[int(rng.integers(3))], x, y, sc, flip=bool(rng.integers(2)))
    L.fog("#f08c7c", 0, H, 0.22, 0.22)
    L.shade_poly(pts + [(W + 4, H), (-4, H)], sand)
    L.poly(pts, "#ffd9a0", 0.75, width=2)
    for _ in range(150):
        x = rng.random() * W
        y = float(yg(np.array([x], np.float32))[0]) + rng.random() * 34 + 2
        s = 2 + rng.random() ** 3 * 11
        L.ellipse(x - s * 0.5, y + s * 0.25, s * 1.3, s * 0.4, "#5a2030", 0.4, n=14)
        L.ellipse(x, y - s * 0.1, s, s * 0.62, "#8a3c3c", n=14)
        L.ellipse(x + s * 0.22, y - s * 0.28, s * 0.62, s * 0.34, "#e08a56", n=14)
    for _ in range(60):
        x = rng.random() * W
        y = float(yg(np.array([x], np.float32))[0]) + 4
        for k in range(7):
            a = -math.pi / 2 + (k - 3) * 0.3 + rng.uniform(-0.1, 0.1)
            l = 8 + rng.random() * 14
            L.poly([(x, y), (x + math.cos(a) * l, y + math.sin(a) * l)], "#8a4a34", width=1.3)
    out["layers"].append(L.save("desert_3"))

    # てまえの かげ
    L = Layer(1.0, h=150)
    rng = np.random.default_rng(61)
    for _ in range(13):
        x, w, h = rng.random() * W, 60 + rng.random() * 110, 24 + rng.random() * 52
        pts = jag(rng, x - w / 2, 152, x - w * 0.18, 150 - h, 9, 5) + jag(rng, x + w * 0.12, 150 - h * 0.92, x + w / 2, 152, 9, 5)
        L.shade_poly(pts, lambda X, Y: ramp(np.clip((Y - (150 - h)) / h, 0, 1), [(0, "#63283a"), (0.5, "#3e1628"), (1, "#22091a")]) * (0.85 + 0.3 * fbm(X, Y, 120, 181, 3)[..., None]))
        L.poly(pts[9:11] + [pts[8]], "#d8704c", 0.45, width=2)
    for _ in range(70):
        x, h = rng.random() * W, 18 + rng.random() * 44
        for k in range(3):
            L.poly([(x + k * 4, 152), (x + k * 5 + 4, 150 - h * 0.6), (x + k * 9 + 8, 150 - h * (1 - k * 0.2))], "#2a0d1c", width=1.8)
    out["fg"] = L.save("desert_fg")

    out["clouds"] = [cloud(f"desert_cloud{i}", 520, 130, 500 + i * 11, "#ffd2b8", "#c4668e", "#6e3a7e", puffs=8 + i, streak=True, alpha=0.9, under="#ffae7c") for i in range(4)]
    return out


# ================================================================ オーロラの ゆきやま
def snow_peaks(scale, base_far, base_near, amp, cells, seed, fog_c, fog_far, forest=0.0, snowline=0.0, low_fog=0.62):
    L = Layer(scale)

    def hf(x, z):
        warp = (fbm(x, z * 700, 7, seed + 1) - 0.5) * 120
        r = ridged(x + warp, z * 560 + warp * 0.5, cells, seed)
        env = 0.3 + 0.7 * smooth(0.3, 0.72, fbm(x, z * 110, cells, seed + 3, 3))
        return (r ** 1.5) * env * np.sin(np.pi * np.clip(z * 0.9 + 0.05, 0, 1)) ** 0.8 * amp

    def cf(x, y, z, hh, n):
        d = lit(n, (0.7, 0.45, 0.55))
        tex = fbm(x, y * 2.0, 90, seed + 5, 4)
        streak = fbm(x * 1.0 + y * 1.4, y * 0.3, 130, seed + 6, 3)
        rock = ramp(d, [(0, "#1b2a52"), (0.5, "#39527e"), (1, "#8aa4c8")])
        snow = ramp(d, [(0, "#4a6aa6"), (0.3, "#7c9ccf"), (0.6, "#c2d8f4"), (0.85, "#eef6ff"), (1, "#ffffff")])
        amt = smooth(0.42, 0.62, n[:, 1] * 0.75 + (tex - 0.5) * 0.55 + (streak - 0.5) * 0.6 + smooth(amp * 0.2, amp * 0.55, hh) * 0.3 + snowline)
        col = lerp(rock, snow, amt[:, None])
        if forest:
            tree = ridged(x, y * 0.45, 260, seed + 8, 3)
            line = smooth(amp * forest, amp * forest * 0.4, hh + (fbm(x, z * 500, 30, seed + 9, 4) - 0.5) * amp * 0.5)
            dark = ramp(tree, [(0, "#0e2440"), (0.5, "#1c3c5c"), (1, "#8fb0d0")])
            col = lerp(col, dark, (line * 0.92)[:, None])
        fogv = np.clip((1 - z) * fog_far + smooth(amp * 0.42, 0, hh) * low_fog, 0, 0.85)
        return lerp(col, rgb(fog_c), fogv[:, None])

    terrain(L, hf, base_far, base_near, cf)
    return L


def snow():
    out = {"layers": []}
    L = snow_peaks(1.0, 420, 560, 440, 4, 201, "#5c86c0", 0.34, snowline=0.1)
    L.fog("#7ea6d8", 440, 590, 0.0, 0.75)
    out["layers"].append(L.save("snow_0"))

    L = snow_peaks(1.0, 500, 592, 230, 5, 221, "#7ba2d4", 0.36, forest=0.55, snowline=0.05, low_fog=0.45)
    L.fog("#a4c4e8", 510, 620, 0.0, 0.6)
    out["layers"].append(L.save("snow_1"))

    # 2: 雪の 丘と もり・こおった 湖
    L = Layer(1.25)

    def h2(x, z):
        r = fbm(x, z * 420, 4, 231, 3)
        return (smooth(0.28, 0.75, r) * 66 + 3) * np.sin(np.pi * np.clip(z * 0.86 + 0.08, 0, 1))

    def c2(x, y, z, hh, n):
        d = lit(n, (0.75, 0.5, 0.4))
        col = ramp(d, [(0, "#5c7fb6"), (0.35, "#8fb0da"), (0.65, "#cfe2f6"), (1, "#f8fcff")])
        ice = smooth(13, 8, hh) * smooth(0.55, 0.75, z)
        shine = fbm(x, y * 5, 36, 233, 3)
        col = lerp(col, ramp(shine, [(0.3, "#3d6aa4"), (0.55, "#6fa0cc"), (0.75, "#d4f0ff")]), ice[:, None])
        col = col * (0.96 + 0.08 * fbm(x, y * 2.5, 300, 235, 2)[:, None])
        return lerp(col, rgb("#8fb4e0"), np.clip((1 - z) * 0.45, 0, 0.6)[:, None])

    terrain(L, h2, 530, 596, c2)

    def top2(x, z):
        return float(lerp(530, 596, z) - h2(np.array([x], np.float32), np.array([z], np.float32))[0])

    small = [pine(250 + i, 54, ["#12304a", "#1f4a62", "#33687a", "#5c92a0"], snow="#eef6ff") for i in range(5)]
    rng = np.random.default_rng(51)
    spots = []
    for _ in range(34):
        x, z = rng.random() * W, rng.random() * 0.55 + 0.1
        for k in range(int(rng.integers(2, 9))):
            spots.append((z + rng.random() * 0.05, x + k * 12 + rng.random() * 10))
    for z, x in sorted(spots):
        L.stamp(small[int(rng.integers(5))], x, top2(x, z) + 3, 0.34 + z * 0.62 + rng.random() * 0.16, "#8fb4e0", (1 - z) * 0.42)
    L.fog("#a8c8ea", 548, 640, 0.0, 0.45)
    out["layers"].append(L.save("snow_2"))

    # 3: てまえの 大きな もみの木と 山小屋
    L = Layer(1.25)
    big = [pine(270 + i, 176, ["#0b2a30", "#15414a", "#225c60", "#3f8482"], snow="#f4faff", snow_shade="#9cbade") for i in range(3)]

    def yg(x):
        return 580 - fbm(x, np.zeros_like(x), 5, 281, 3) * 46

    def gy(x):
        return float(yg(np.array([x], np.float32))[0])

    rng = np.random.default_rng(71)
    for x, sc in ((60, 0.78), (130, 1.05), (196, 0.6), (640, 0.9), (700, 0.62), (1040, 0.72), (1108, 1.12), (1172, 0.8), (1590, 0.95), (1662, 0.66), (1860, 0.55)):
        y = gy(x) + 12
        L.ellipse(x - 22 * sc, y - 6, 56 * sc, 9 * sc, "#4a6aa0", 0.45, blur=4)
        L.stamp(big[int(rng.integers(3))], x, y, sc, flip=bool(rng.integers(2)))
    L.fog("#8fb4e0", 0, H, 0.12, 0.12)

    def cabin(x, y, s):
        L.ellipse(x, y + 2, s * 0.95, s * 0.12, "#41609a", 0.5, blur=4)
        L.rect(x - s * 0.55, y - s * 0.55, s * 1.1, s * 0.57, "#6a3e32")
        for k in range(6):
            yy = y - s * 0.55 + k * s * 0.095
            L.rect(x - s * 0.57, yy, s * 1.14, s * 0.02, "#3c2024", 0.8)
            L.rect(x - s * 0.55, yy + s * 0.022, s * 1.1, s * 0.015, "#a8664a", 0.6)
        L.rect(x + s * 0.2, y - s * 1.02, s * 0.14, s * 0.3, "#5a3438")
        L.rect(x + s * 0.18, y - s * 1.06, s * 0.18, s * 0.06, "#f4faff")
        roof = [(x - s * 0.72, y - s * 0.5), (x - s * 0.04, y - s * 1.02), (x + s * 0.72, y - s * 0.5)]
        L.poly(roof, "#3a2430")
        L.poly([(x - s * 0.76, y - s * 0.53), (x - s * 0.04, y - s * 1.1), (x + s * 0.76, y - s * 0.53), (x + s * 0.66, y - s * 0.5), (x - s * 0.04, y - s * 0.97), (x - s * 0.66, y - s * 0.5)], "#f6fbff")
        L.poly([(x - s * 0.04, y - s * 1.1), (x + s * 0.76, y - s * 0.53), (x + s * 0.66, y - s * 0.5), (x - s * 0.04, y - s * 0.97)], "#c4d8f0")
        for wx in (-0.4, 0.14):
            L.rect(x + s * wx, y - s * 0.4, s * 0.25, s * 0.22, "#3c2024")
            L.rect(x + s * (wx + 0.025), y - s * 0.38, s * 0.2, s * 0.17, "#ffd56a")
            L.rect(x + s * (wx + 0.115), y - s * 0.38, s * 0.02, s * 0.17, "#8a4a28")
            L.rect(x + s * (wx + 0.025), y - s * 0.3, s * 0.2, s * 0.02, "#8a4a28")
            L.glow(x + s * (wx + 0.125), y - s * 0.3, s * 0.45, "#ffa83c", 0.55)
        L.rect(x - s * 0.08, y - s * 0.34, s * 0.17, s * 0.36, "#8a4a34")
        L.glow(x, y - s * 0.02, s * 0.9, "#ffb050", 0.28, ry=s * 0.16)
        for k in range(5):
            L.ellipse(x + s * (0.3 + k * 0.07), y - s * (1.14 + k * 0.14), s * (0.06 + k * 0.022), s * (0.05 + k * 0.018), "#cfdcf0", 0.34 - k * 0.05, blur=2)

    cabin(460, gy(460) + 6, 78)
    cabin(1420, gy(1420) + 6, 66)
    xs = np.arange(0, W + 1, 4, np.float32)
    pts = list(zip(xs, yg(xs)))

    def snowfield(X, Y):
        c = ramp(np.clip((Y - 540) / 120, 0, 1), [(0, "#f6fbff"), (0.3, "#d4e6f8"), (0.7, "#96b6e0"), (1, "#6a8cc0")])
        n = fbm(X + Y * 2, Y * 2, 26, 283, 4)
        return np.clip(c * (0.9 + 0.2 * n[..., None]), 0, 1)

    L.shade_poly(pts + [(W + 4, H), (-4, H)], snowfield)
    L.poly(pts, "#ffffff", 0.95, width=2.4)
    for _ in range(260):
        x = rng.random() * W
        y = gy(x) + rng.random() * 36 + 3
        L.ellipse(x, y, 0.8 + rng.random(), 0.8, "#ffffff", 0.95, n=8)
    # ゆきだるま
    for x in (890, 1760):
        y = gy(x) + 8
        L.ellipse(x - 6, y, 24, 5, "#5a7ab0", 0.45, blur=2)
        for cy, r in ((14, 17), (38, 12)):
            L.ellipse(x, y - cy, r, r, "#b4cbe8")
            L.ellipse(x + 2.5, y - cy - 2.5, r * 0.8, r * 0.8, "#fbfdff")
        L.rect(x - 9, y - 60, 18, 12, "#2c4a8a")
        L.rect(x - 13, y - 50, 26, 3.5, "#2c4a8a")
        L.rect(x - 11, y - 29, 24, 5, "#e2524a")
        L.poly([(x + 8, y - 27), (x + 14, y - 12), (x + 8, y - 11)], "#e2524a")
        for dx in (-1, 7):
            L.ellipse(x + dx, y - 41, 1.7, 1.7, "#20284a")
        L.poly([(x + 3, y - 37), (x + 16, y - 35), (x + 3, y - 34)], "#ff9a3c")
    out["layers"].append(L.save("snow_3"))

    # てまえ
    L = Layer(1.0, h=190)
    dark = [pine(290 + i, 140, ["#061c28", "#0d2c3a", "#16404e", "#2a5c68"], snow="#c4dcf4", snow_shade="#6e90bc") for i in range(3)]
    rng = np.random.default_rng(81)
    for x in (90, 150, 560, 930, 990, 1340, 1420, 1800):
        L.stamp(dark[int(rng.integers(3))], x + rng.uniform(-20, 20), 178, 0.6 + rng.random() * 0.45, flip=bool(rng.integers(2)))

    def yf(x):
        return 158 - fbm(x, np.zeros_like(x), 6, 291, 3) * 46

    pts = list(zip(xs, yf(xs)))
    L.shade_poly(pts + [(W + 4, 192), (-4, 192)], lambda X, Y: ramp(np.clip((Y - 112) / 78, 0, 1), [(0, "#e8f3ff"), (0.45, "#a8c4e8"), (1, "#54749e")]) * (0.92 + 0.16 * fbm(X + Y * 3, Y, 40, 293, 4)[..., None]))
    L.poly(pts, "#ffffff", 0.9, width=2.2)
    out["fg"] = L.save("snow_fg")

    out["clouds"] = [cloud(f"snow_cloud{i}", 440, 170, 600 + i * 17, "#d4e4fa", "#8ea8d4", "#4a6498", puffs=9 + i % 3, alpha=0.55) for i in range(4)]
    out["stars"] = starfield("snow_stars", 7, ("#3a5ab0", "#7ca4e8", "#e2f0ff"), 0.42, count=500)
    out["aurora"] = [aurora_band("snow_aurora0", 11, ("#46ffb4", "#3cc8ff", "#8a5cff"), 250, 120),
                     aurora_band("snow_aurora1", 29, ("#7affd8", "#46a0ff", "#c064ff"), 320, 80)]
    return out


def aurora_band(name, seed, cols, base, wave):
    """ゆれる ひかりの カーテン（ゲームの なかで ゆっくり うごかす）"""
    L = Layer(0.75, h=480)
    X, Y = L.grid()
    x = X[0]
    bottom = base + (fbm(x, np.zeros_like(x), 4, seed, 4) - 0.5) * wave * 2 + np.sin(x / W * 2 * np.pi * 3 + seed) * wave * 0.3
    strength = smooth(0.28, 0.72, fbm(x, np.zeros_like(x), 5, seed + 1, 4))
    rays = 0.6 + 1.7 * (fbm(x, np.zeros_like(x), 120, seed + 2, 3) - 0.38)
    tall = 110 + 170 * fbm(x, np.zeros_like(x), 14, seed + 3, 3)
    up = (bottom[None, :] - Y) / tall[None, :]
    body = np.where(up >= 0, np.exp(-up * 2.0) * (0.45 + 0.55 * smooth(0.0, 0.3, up)), 0.45 * np.exp(up * 5.5))
    a = np.clip(body * strength[None, :] * rays[None, :] * 0.95, 0, 1) * smooth(0, 40, Y)
    col = ramp(np.clip(up, 0, 1), [(0, cols[0]), (0.16, cols[0]), (0.5, cols[1]), (1, cols[2])])
    L.over(col, a.astype(np.float32))
    return L.save(name, q=84)


# ================================================================ よぞらの ネオンシティ
def windows(L, emit, rng, x, y, w, h, ww, wh, gx, gy, p, cols, bright=1.0, dark="#0c0a24"):
    """まどの れつ。ついた まどは emit にも かく（ひかりを にじませる）"""
    wx = x + gx
    nx = int((w - gx) // (ww + gx))
    if nx < 1:
        return
    wx = x + (w - nx * (ww + gx) + gx) / 2
    floors = int((min(h, 768 - y) - gy) // (wh + gy))
    for j in range(floors):
        yy = y + gy + j * (wh + gy)
        run = None
        for i in range(nx):
            xx = wx + i * (ww + gx)
            if rng.random() < 0.55 and run is not None:
                on, c = run
            else:
                on = rng.random() < p
                c = cols[int(rng.integers(len(cols)))]
                run = (on, c)
            if on:
                k = bright * (0.55 + rng.random() * 0.45)
                col = np.clip(rgb(c) * k, 0, 1)
                L.rect(xx, yy, ww, wh, col)
                L.rect(xx, yy + wh * 0.62, ww, wh * 0.38, col * 0.72)
                glow_rect(L, emit, xx, yy, ww, wh, col)
            else:
                L.rect(xx, yy, ww, wh, dark, 0.55)


def glow_rect(L, emit, x, y, w, h, col):
    s = L.s
    x0, x1 = int(x * s), int((x + w) * s)
    y0, y1 = max(0, int(y * s)), min(L.h, int((y + h) * s))
    if y1 <= y0:
        return
    emit[np.ix_(np.arange(y0, y1), np.arange(x0, x1) % L.w)] = col


def building(L, emit, rng, x, top, w, style, face, side, rim, win):
    """まちの ビル（正面 と 横の 面、やねの かざり）"""
    sw = w * 0.2
    grad = lambda c0, c1: (lambda X, Y: lerp(rgb(c0), rgb(c1), smooth(top, 620, Y)[..., None]) * (0.95 + 0.1 * fbm(X, Y, 240, 301, 2)[..., None]))
    if style == 1:  # だんだん
        for k, (wk, hk) in enumerate(((0.55, 46), (0.78, 24), (1.0, 0))):
            bx = x + w * (1 - wk) / 2
            yy = top - hk
            L.shade_poly([(bx, yy), (bx + w * wk, yy), (bx + w * wk, top + 2 if hk else H), (bx, top + 2 if hk else H)], grad(face[0], face[1]))
            L.rect(bx, yy, w * wk, 2, rim, 0.8)
    elif style == 2:  # まるい やね
        L.shade_poly([(x, top), (x + w, top), (x + w, H), (x, H)], grad(face[0], face[1]))
        t = np.linspace(math.pi, 2 * math.pi, 24)
        L.shade_poly(list(zip(x + w / 2 + np.cos(t) * w / 2, top + 1 + np.sin(t) * w * 0.3)), grad(face[0], face[1]))
        L.poly(list(zip(x + w / 2 + np.cos(t) * w / 2, top + 1 + np.sin(t) * w * 0.3)), rim, 0.85, width=1.8)
        L.rect(x + w / 2 - 1, top - w * 0.3 - 26, 2, 26, face[0])
    elif style == 3:  # ななめ
        L.shade_poly([(x, top), (x + w, top - w * 0.34), (x + w, H), (x, H)], grad(face[0], face[1]))
        L.poly([(x, top), (x + w, top - w * 0.34)], rim, 0.9, width=2)
    else:
        L.shade_poly([(x, top), (x + w, top), (x + w, H), (x, H)], grad(face[0], face[1]))
        L.rect(x, top, w, 2, rim, 0.85)
    L.shade_poly([(x + w - sw, top + (0 if style != 3 else -w * 0.27)), (x + w, top - (0 if style != 3 else w * 0.34)), (x + w, H), (x + w - sw, H)], grad(side, face[1]))
    L.rect(x + w - 1.6, top - (w * 0.34 if style == 3 else 0), 1.6, H - top, rim, 0.55)
    ww, wh, gx, gy, p, bright = win
    if rng.random() < 0.28:  # よこじまの まど
        yy = top + 12
        while yy < 700:
            on = rng.random() < p * 1.6
            col = rgb(("#ffd68a", "#8fe8ff", "#d8a8ff")[int(rng.integers(3))]) * bright * (0.8 if on else 0)
            if on:
                L.rect(x + 5, yy, w - sw - 9, wh * 0.55, col)
                glow_rect(L, emit, x + 5, yy, w - sw - 9, wh * 0.55, col * 0.6)
            else:
                L.rect(x + 5, yy, w - sw - 9, wh * 0.55, "#0c0a24", 0.5)
            yy += wh + gy
    else:
        windows(L, emit, rng, x + 2, top, w - sw - 2, H - top, ww, wh, gx, gy, p, ["#ffd68a", "#ffc46a", "#fff0c8", "#8fe8ff"], bright)
        windows(L, emit, rng, x + w - sw, top + 4, sw, H - top, ww * 0.5, wh, gx * 0.6, gy, p * 0.6, ["#c8a0ff", "#8ab8ff"], bright * 0.7)
    if rng.random() < 0.3 and style == 0:
        ax = x + w * (0.2 + rng.random() * 0.4)
        L.rect(ax, top - 30, 2, 30, face[0])
        L.ellipse(ax + 1, top - 30, 2.4, 2.4, "#ff5a70")
        L.glow(ax + 1, top - 30, 9, "#ff5a70", 0.8)


def city_row(L, emit, rng, hmin, hmax, wmin, wmax, base, face, side, rim, win, gap=(2, 16)):
    x = 0.0
    while x < W - wmin * 0.5:
        w = wmin + rng.random() * (wmax - wmin)
        if x + w > W - wmin:
            w = W - x - 2
        top = base - (hmin + rng.random() ** 1.3 * (hmax - hmin))
        style = int(rng.choice([0, 0, 0, 1, 2, 3]))
        building(L, emit, rng, x, top, w, style, face, side, rim, win)
        x += w + (gap[0] + rng.random() * (gap[1] - gap[0]) if rng.random() < 0.5 else 0)


def night():
    out = {"layers": []}

    # 0: とおくの まち・タワー・かんらんしゃ
    L = Layer(1.0)
    emit = np.zeros((L.h, L.w, 3), np.float32)
    rng = np.random.default_rng(301)
    city_row(L, emit, rng, 60, 210, 34, 74, 520, ("#3a2a6e", "#6a3486"), "#2c2260", "#9a78d8", (3, 3.4, 4, 6, 0.28, 0.75), gap=(0, 8))
    # タワー
    tx, top, base = 620, 150, 520
    def tw(y):
        t = (base - y) / (base - top)
        return 62 * (1 - t) ** 2.2 + 5
    for k in range(48):
        y0, y1 = lerp(base, top, k / 48), lerp(base, top, (k + 1) / 48)
        c = "#ff9a4a" if int(k / 6) % 2 == 0 else "#ffe2c0"
        for s in (-1, 1):
            L.poly([(tx + s * tw(y0), y0), (tx + s * tw(y1), y1)], c, width=2.6)
            L.poly([(tx + s * tw(y0), y0), (tx - s * tw(y1), y1)], c, 0.7, width=1.1)
        L.poly([(tx - tw(y0), y0), (tx + tw(y0), y0)], c, 0.75, width=1.1)
    for y, hw in ((388, 30), (262, 18)):
        L.rect(tx - hw, y, hw * 2, 13, "#ffe9c4")
        L.rect(tx - hw, y + 8, hw * 2, 5, "#ff9a4a")
        glow_rect(L, emit, tx - hw, y, hw * 2, 13, rgb("#ffd28a"))
    L.rect(tx - 1.5, top - 46, 3, 46, "#ffc080")
    L.glow(tx, top - 46, 16, "#ff5a70", 1.0)
    L.glow(tx, 360, 150, "#ff8a3c", 0.22, ry=230)
    # かんらんしゃ
    cx, cy, R = 1420, 352, 112
    L.poly([(cx, cy), (cx - 62, 540)], "#7a62c0", width=5)
    L.poly([(cx, cy), (cx + 62, 540)], "#7a62c0", width=5)
    ring = ["#ff6ad0", "#ffd84a", "#5cf0ff", "#8aff7a"]
    for k in range(16):
        a = k / 16 * 2 * math.pi
        px, py = cx + math.cos(a) * R, cy + math.sin(a) * R
        L.poly([(cx, cy), (px, py)], "#a890e8", 0.6, width=1.2)
    t = np.linspace(0, 2 * math.pi, 97)
    for r, c in ((R, "#c0a8ff"), (R - 12, "#8a70d0")):
        L.poly(list(zip(cx + np.cos(t) * r, cy + np.sin(t) * r)), c, width=2.2)
    for k in range(16):
        a = k / 16 * 2 * math.pi
        px, py = cx + math.cos(a) * R, cy + math.sin(a) * R
        c = ring[k % 4]
        L.ellipse(px, py + 8, 8, 7, c)
        L.rect(px - 6, py + 6, 12, 3.5, "#2a1a50")
        L.glow(px, py + 6, 17, c, 0.55)
    for k in range(48):
        a = k / 48 * 2 * math.pi
        L.ellipse(cx + math.cos(a) * (R - 6), cy + math.sin(a) * (R - 6), 2.2, 2.2, ring[k % 4], n=8)
    L.ellipse(cx, cy, 9, 9, "#ffe2ff")
    L.glow(cx, cy, 34, "#ff9ad8", 0.9)
    city_row(L, emit, rng, 30, 100, 40, 90, 556, ("#2e2262", "#5a2c7c"), "#231a54", "#8a68cc", (3, 3.4, 4, 6, 0.24, 0.65), gap=(0, 6))
    L.bloom(emit, 8, 0.75)
    L.fog("#6a2e88", 380, 600, 0.0, 0.66)
    L.fog("#4a2a7c", 0, 768, 0.14, 0.14)
    out["layers"].append(L.save("night_0"))

    # 1: 中くらいの ビル
    L = Layer(1.0)
    emit = np.zeros((L.h, L.w, 3), np.float32)
    rng = np.random.default_rng(311)
    city_row(L, emit, rng, 70, 220, 62, 128, 548, ("#241a56", "#3c2070"), "#181244", "#7a6ae0", (5, 6, 6, 9, 0.3, 0.82), gap=(8, 70))
    L.bloom(emit, 9, 0.6)
    L.fog("#57237a", 430, 620, 0.0, 0.55)
    out["layers"].append(L.save("night_1"))

    # 2: ネオンの まち
    L = Layer(1.25)
    emit = np.zeros((L.h, L.w, 3), np.float32)
    rng = np.random.default_rng(321)
    city_row(L, emit, rng, 45, 150, 100, 180, 566, ("#1a1444", "#261656"), "#100c32", "#b07aff", (8, 10, 9, 12, 0.24, 0.88), gap=(20, 110))

    signs = [("ジム", "#ff4fd8"), (None, "#3ff6ff"), ("マッスル", "#ffe14a"), ("24H", "#7dff6a"), ("プロテイン", "#ff4fd8"), ("★", "#3ff6ff"), (None, "#ffe14a"), ("きんにく", "#7dff6a")]
    for i, (text, c) in enumerate(signs):
        x = (i + 0.18 + rng.random() * 0.4) * (W / len(signs))
        hh = 52 if text is None else 46
        font = ImageFont.truetype(FONT_PATH, int(25 * L.s))
        tw_ = 90 if text is None else max(72, font.getbbox(text)[2] / L.s + 30)
        y = 396 + rng.random() * 84
        L.rect(x + tw_ / 2 - 3, y + hh, 6, 620 - y - hh, "#0c0a28")
        L.rect(x - 2, y - 2, tw_ + 4, hh + 4, "#0a0620", 0.94)
        col = rgb(c)
        for bx, by, bw, bh in ((x + 4, y + 4, tw_ - 8, 3), (x + 4, y + hh - 7, tw_ - 8, 3), (x + 4, y + 4, 3, hh - 8), (x + tw_ - 7, y + 4, 3, hh - 8)):
            L.rect(bx, by, bw, bh, col)
            glow_rect(L, emit, bx, by, bw, bh, col)
        if text is None:
            mid = y + hh / 2
            for bx, by, bw, bh in ((x + 24, mid - 3, tw_ - 48, 6), (x + 17, mid - 15, 9, 30), (x + tw_ - 26, mid - 15, 9, 30), (x + 11, mid - 9, 5, 18), (x + tw_ - 16, mid - 9, 5, 18)):
                L.rect(bx, by, bw, bh, col)
                glow_rect(L, emit, bx, by, bw, bh, col)
        else:
            im = Image.new("L", (int(tw_ * L.s), int(hh * L.s)), 0)
            ImageDraw.Draw(im).text((im.width / 2, im.height / 2 + L.s), text, font=font, fill=255, anchor="mm", stroke_width=max(1, int(0.5 * L.s)), stroke_fill=255)
            m = np.asarray(im, np.float32) / 255
            x0, y0 = int(x * L.s), int(y * L.s)
            L.over(lerp(col, np.ones(3, np.float32), 0.62), m, x0, y0)
            rows = np.arange(y0, y0 + m.shape[0])
            cols_ = np.arange(x0, x0 + m.shape[1]) % L.w
            emit[np.ix_(rows, cols_)] = np.maximum(emit[np.ix_(rows, cols_)], col * m[..., None])
    L.bloom(emit, 10, 0.95)
    L.fog("#3a1660", 500, 640, 0.0, 0.4)
    out["layers"].append(L.save("night_2"))

    # 3: てまえの おくじょうと こうか線の でんしゃ
    L = Layer(1.25)
    emit = np.zeros((L.h, L.w, 3), np.float32)
    rng = np.random.default_rng(331)
    # でんしゃ（高架の 上）
    deck = 524
    for i in range(5):
        x = 690 + i * 118
        body = [(x, deck - 34), (x + 112, deck - 34), (x + 112, deck - 2), (x, deck - 2)]
        if i == 4:
            body = [(x, deck - 34), (x + 88, deck - 34), (x + 112, deck - 16), (x + 112, deck - 2), (x, deck - 2)]
        L.shade_poly(body, lambda X, Y: ramp(np.clip((Y - (deck - 34)) / 32, 0, 1), [(0, "#8a90c8"), (0.15, "#4a4e88"), (1, "#23244e")]))
        L.rect(x + 2, deck - 10, 108, 3, "#3ff6ff", 0.8)
        for k in range(5):
            if i == 4 and k == 4:
                continue
            col = rgb("#ffe6a8") * (0.8 + rng.random() * 0.2)
            L.rect(x + 8 + k * 20, deck - 27, 14, 12, col)
            glow_rect(L, emit, x + 8 + k * 20, deck - 27, 14, 12, col)
    L.rect(0, deck - 2, W, 11, "#1c1844")
    L.rect(0, deck - 2, W, 1.6, "#8a7ae0", 0.9)
    for k in range(16):
        x = k * 120 + 20
        L.poly([(x, deck + 9), (x + 16, deck + 9), (x + 12, 640), (x + 4, 640)], "#171340")
        L.poly([(x + 8, deck + 9), (x + 60, deck + 30), (x + 112, deck + 9)], "#171340", width=3)
    x = 0.0
    while x < W - 10:
        w = 120 + rng.random() * 150
        if x + w > W - 130:
            w = W - x
        top = 548 + rng.random() * 36
        L.shade_poly([(x, top), (x + w, top), (x + w, H), (x, H)], lambda X, Y: lerp(rgb("#171238"), rgb("#0a0820"), smooth(540, 700, Y)[..., None]))
        L.rect(x, top, w, 2.2, "#c27aff", 0.85)
        L.rect(x, top + 2, w, 5, "#2a2258")
        windows(L, emit, rng, x + 4, top + 8, w - 8, 120, 13, 9, 15, 13, 0.3, ["#ffd678", "#78e6ff"], 0.85)
        k = rng.random()
        if k < 0.3:
            tx_ = x + w * 0.55
            L.rect(tx_, top - 30, 3, 30, "#100c30")
            L.rect(tx_ + 34, top - 30, 3, 30, "#100c30")
            L.shade_poly([(tx_ - 6, top - 68), (tx_ + 43, top - 68), (tx_ + 43, top - 26), (tx_ - 6, top - 26)], lambda X, Y: ramp(np.clip((X - tx_ + 6) / 49, 0, 1), [(0, "#4a3c84"), (0.4, "#2c2460"), (1, "#140f38")]))
            L.poly([(tx_ - 9, top - 68), (tx_ + 18, top - 84), (tx_ + 46, top - 68)], "#332870")
        elif k < 0.6:
            for j in range(int(rng.integers(2, 4))):
                ax = x + 18 + j * 34
                L.rect(ax, top - 16, 26, 16, "#221c52")
                L.rect(ax, top - 16, 26, 2, "#7a6ad0", 0.8)
                L.ellipse(ax + 13, top - 8, 6, 6, "#0e0a28")
        else:
            ax = x + w * 0.3
            L.rect(ax, top - 58, 3, 58, "#1a1446")
            L.rect(ax - 13, top - 46, 29, 2.6, "#1a1446")
            L.rect(ax - 9, top - 34, 21, 2.6, "#1a1446")
            L.ellipse(ax + 1.5, top - 60, 2.6, 2.6, "#ff5a70")
            L.glow(ax + 1.5, top - 60, 11, "#ff5a70", 0.9)
        x += w + rng.random() * 30
    L.bloom(emit, 8, 0.7)
    out["layers"].append(L.save("night_3"))

    # てまえの フェンス
    L = Layer(1.0, h=150)
    rng = np.random.default_rng(341)
    for x in np.arange(0, W, 24):
        L.poly([(x, 66), (x + 48, 150)], "#05030f", 0.9, width=1.6)
        L.poly([(x + 48, 66), (x, 150)], "#05030f", 0.9, width=1.6)
    for y, h in ((68, 8), (110, 5)):
        L.rect(0, y, W, h, "#0a0720")
        L.rect(0, y, W, 1.5, "#ff4fd8", 0.6)
    for x in np.arange(0, W, 96):
        L.rect(x, 60, 8, 90, "#0a0720")
        L.rect(x + 6, 60, 1.6, 90, "#8a5ae0", 0.6)
        L.ellipse(x + 4, 60, 6, 4, "#0a0720")
    for _ in range(9):
        x, w, h = rng.random() * W, 130 + rng.random() * 170, 26 + rng.random() * 26
        L.poly([(x, 152), (x, 150 - h + 8), (x + 10, 150 - h), (x + w - 10, 150 - h), (x + w, 150 - h + 8), (x + w, 152)], "#05030f")
        L.rect(x + 10, 150 - h, w - 20, 1.4, "#5a4aa8", 0.5)
    out["fg"] = L.save("night_fg")

    out["clouds"] = [cloud(f"night_cloud{i}", 500, 130, 700 + i * 19, "#8a70c4", "#4a3484", "#23164e", puffs=8 + i, streak=True, alpha=0.62, under="#7a3a90") for i in range(4)]
    out["stars"] = starfield("night_stars", 17, ("#4a2a8a", "#9a5ac0", "#e8c8ff"), 0.36, count=600)
    out["moon"] = moon("night_moon", 52)
    return out


def moon(name, r):
    d = r * 2 + 8
    s = 3
    n = int(d * s)
    X, Y = np.meshgrid((np.arange(n) + 0.5) / s - d / 2, (np.arange(n) + 0.5) / s - d / 2)
    rr = np.sqrt(X ** 2 + Y ** 2)
    a = np.clip((r - rr) * s + 0.5, 0, 1)
    nx, ny = X / r, Y / r
    nz = np.sqrt(np.clip(1 - nx ** 2 - ny ** 2, 0, 1))
    shade = np.clip(0.62 + 0.45 * (-nx * 0.45 - ny * 0.5 + nz * 0.75), 0, 1)
    col = ramp(shade, [(0.45, "#a89cd4"), (0.75, "#e2daf4"), (1, "#fffdf2")])
    u, v = X * 6 + 600, Y * 6 + 600
    mare = smooth(0.48, 0.66, fbm(u, v, 9, 351, 5))
    col = col * (1 - mare[..., None] * 0.2)
    rng = np.random.default_rng(9)
    for _ in range(26):
        cx, cy = rng.uniform(-0.8, 0.8) * r, rng.uniform(-0.8, 0.8) * r
        cr = 1.5 + rng.random() ** 3 * 9
        q = np.sqrt((X - cx) ** 2 + (Y - cy) ** 2) / cr
        inside = smooth(1.0, 0.8, q)
        rimv = np.exp(-((q - 1.05) / 0.16) ** 2)
        side = ((X - cx) + (Y - cy)) / cr
        col = col * (1 - inside[..., None] * 0.13)
        col = col + (rimv * np.clip(side, -1, 1) * 0.16)[..., None]
    col = col * (0.95 + 0.1 * fbm(u * 3, v * 3, 40, 353, 4)[..., None])
    out = (np.clip(np.concatenate([col, a[..., None]], -1), 0, 1) * 255 + 0.5).astype(np.uint8)
    path = os.path.join(OUT, name + ".webp")
    Image.fromarray(out, "RGBA").save(path, "WEBP", quality=92, method=6)
    with open(path, "rb") as fp:
        tag = hashlib.sha1(fp.read()).hexdigest()[:8]
    return {"src": f"assets/bg/{name}.webp?h={tag}", "w": d, "h": d}


THEMES = {"meadow": meadow, "desert": desert, "snow": snow, "night": night}


def read_data():
    if not os.path.exists(DATA):
        return {}
    with open(DATA, encoding="utf-8") as fp:
        m = re.search(r"const BG_ART = (\{.*\});", fp.read(), re.S)
    return json.loads(m.group(1)) if m else {}


def main():
    os.makedirs(OUT, exist_ok=True)
    data = read_data()
    for name in sys.argv[1:] or list(THEMES):
        print(name, flush=True)
        data[name] = THEMES[name]()
    with open(DATA, "w", encoding="utf-8", newline="\n") as fp:
        fp.write("'use strict';\n/* ステージの はいけい画像（tools/build_backgrounds.py で 自動生成） */\n"
                 f"const BG_ART = {json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True)};\n")
    with open(os.path.join(REPO, "index.html"), encoding="utf-8") as fp:
        html = fp.read()
    with open(DATA, "rb") as fp:
        tag = hashlib.sha1(fp.read()).hexdigest()[:8]
    new = re.sub(r'(js/bg-data\.js\?v=)[^"]+', r"\g<1>" + tag, html)
    with open(os.path.join(REPO, "index.html"), "w", encoding="utf-8", newline="") as fp:
        fp.write(new)


if __name__ == "__main__":
    main()
