"""ゴールの 絵（アーチ・表彰台・トロフィー・風船）を つくる（build_sprites.py から よばれる）

原点: podium / arch は 地面の まんなか。大きさは ゲームの あたり判定（3だんの 台）に あわせて ある。
"""
import math
import numpy as np

from build_backgrounds import rgb, lerp, smooth, ramp

PODIUM_W, PODIUM_H = 212, 124   # 地面 = y 116
ARCH_W, ARCH_H = 380, 492       # 地面 = y 484、まんなか = x 190
TROPHY_W, TROPHY_H = 116, 116   # だいの そこ = y 108
BALLOON_W, BALLOON_H = 44, 60   # むすびめ = (22, 54)

GOLD = [(0, "#fffbe0"), (0.28, "#ffe27a"), (0.52, "#f2b224"), (0.74, "#b97508"), (1, "#ffd45a")]


def goal_art(B):
    """B = build_sprites の 道具（grid, over, rbox, ...）"""
    over, rbox, cover, bevel, relight, noise, grid, blank = B.over, B.rbox, B.cover, B.bevel, B.relight, B.noise, B.grid, B.blank

    def gold(img, d, Y, y0, y1, r=4, spec=0.9, lw=1.3):
        over(img, rgb("#5a3200"), cover(d - lw))
        base = ramp(np.clip((Y - y0) / max(1, y1 - y0), 0, 1), GOLD)
        over(img, relight(bevel(d, r), base, spec, 24, 0.62), cover(d))

    def star(X, Y, cx, cy, r1, r2):
        """星の 形の 距離（中が マイナス）"""
        ang = np.arctan2(X - cx, -(Y - cy))
        rr = np.sqrt((X - cx) ** 2 + (Y - cy) ** 2)
        k = math.pi / 5
        a = np.abs(np.mod(ang + k, 2 * k) - k)
        px, py = rr * np.cos(a), rr * np.sin(a)
        ax, ay, bx, by = r1, 0.0, r2 * math.cos(k), r2 * math.sin(k)
        ex, ey = bx - ax, by - ay
        t = np.clip(((px - ax) * ex + (py - ay) * ey) / (ex * ex + ey * ey), 0, 1)
        dist = np.sqrt((px - ax - t * ex) ** 2 + (py - ay - t * ey) ** 2)
        inside = (ex * (py - ay) - ey * (px - ax)) > 0
        return np.where(inside, -dist, dist)

    # ------------------------------------------------------------ 表彰台
    def podium():
        W, H = PODIUM_W, PODIUM_H
        X, Y = grid(W, H)
        img = blank(W, H)
        c, ground = W / 2, 116
        over(img, rgb("#000000"), np.exp(-(((X - c) / 104) ** 2 + ((Y - ground - 1) / 5) ** 2) ** 2) * 0.4)
        # (はば, 上の y, 下の y)
        for k, (w, top, bot) in enumerate(((192, ground - 36, ground), (150, ground - 68, ground - 36), (110, ground - 98, ground - 68))):
            d = rbox(X, Y, c, (top + bot) / 2, w / 2, (bot - top) / 2, 6)
            over(img, rgb("#2a2450"), cover(d - 1.6))
            n1 = noise(X, Y, 16, 210 + k, 4, 256)
            vein = np.exp(-((noise(X, Y, 32, 220 + k, 5, 256) - 0.5) / 0.028) ** 2)
            base = ramp(np.clip((Y - top) / (bot - top), 0, 1), [(0, "#ffffff"), (0.55, "#eef0fb"), (1, "#bcc2e4")])
            base = np.clip(base + (n1 - 0.5)[..., None] * 0.09, 0, 1)
            base = lerp(base, rgb("#9aa0cc"), (vein * 0.5)[..., None])
            over(img, relight(bevel(d, 5), base, 0.55, 26, 0.7), cover(d))
            # 金の ふち（上）と ほそい 帯（下）
            lip = rbox(X, Y, c, top + 3.6, w / 2 + 3, 4.6, 4)
            over(img, rgb("#000000"), cover(rbox(X, Y, c, top + 9.5, w / 2 + 1, 3, 3)) * 0.22)
            gold(img, lip, Y, top - 1, top + 8, 3.4)
            gold(img, rbox(X, Y, c, bot - 3.6, w / 2 - 5, 1.6, 1.4), Y, bot - 5, bot - 2, 1.4, 0.6, 0.7)
            # びょう
            for sx in (c - w / 2 + 9, c + w / 2 - 9):
                gold(img, np.sqrt((X - sx) ** 2 + (Y - (top + bot) / 2 - 3) ** 2) - 3.4, Y, (top + bot) / 2 - 7, (top + bot) / 2 + 2, 3, 1.0, 1.0)
        # 赤い じゅうたん（まんなか）
        for k, (top, bot) in enumerate(((ground - 98, ground - 68), (ground - 68, ground - 36), (ground - 36, ground))):
            half = 24 + k * 4
            d = rbox(X, Y, c, (top + 7 + bot) / 2, half, (bot - top - 7) / 2 + 0.5, 1.5)
            shadow = smooth(9, 0, Y - (top + 7))
            base = ramp(np.clip(np.abs(X - c) / half, 0, 1), [(0, "#ff5a6a"), (0.7, "#e01c3c"), (1, "#9a0c26")])
            base = np.clip(base * (1 - 0.32 * shadow)[..., None] + (noise(X, Y, 2, 230, 2, 128) - 0.5)[..., None] * 0.12, 0, 1)
            over(img, base, cover(d))
            for sx in (c - half + 3, c + half - 3):
                over(img, rgb("#ffd45a"), cover(rbox(X, Y, sx, (top + 7 + bot) / 2, 1.3, (bot - top - 7) / 2, 0.6)))
        # まんなかの メダル
        cy = ground - 17
        rr = np.sqrt((X - c) ** 2 + (Y - cy) ** 2)
        gold(img, rr - 15.5, Y, cy - 15, cy + 15, 4, 1.0, 1.6)
        over(img, ramp(np.clip(rr / 11, 0, 1), [(0, "#5a7cff"), (1, "#1c2a9a")]), cover(rr - 10.8))
        gold(img, star(X, Y, c, cy + 0.6, 9.4, 4.2), Y, cy - 9, cy + 8, 2.4, 1.0, 0.8)
        return img

    # ------------------------------------------------------------ アーチ
    def arch():
        W, H = ARCH_W, ARCH_H
        X, Y = grid(W, H)
        img = blank(W, H)
        c, ground = W / 2, 484
        top_y = ground - 362  # 柱の てっぺん
        for side in (-1, 1):
            px = c + side * 150
            over(img, rgb("#000000"), np.exp(-(((X - px) / 30) ** 2 + ((Y - ground - 1) / 5) ** 2) ** 2) * 0.38)
            # しましまの 柱
            d = rbox(X, Y, px, (top_y + ground) / 2, 12.5, (ground - top_y) / 2, 3)
            over(img, rgb("#4a1030"), cover(d - 1.8))
            u = np.clip((X - px) / 12.5, -1, 1)
            ang = np.arcsin(u)
            stripe = smooth(-0.18, 0.18, np.sin((Y + ang * 17 * side) / 44 * 2 * math.pi))
            base = lerp(rgb("#ffffff"), rgb("#f4284e"), stripe[..., None])
            lit = np.clip(np.cos(ang + 0.6), 0, 1)
            col = base * (0.5 + 0.56 * lit)[..., None] + (np.exp(-((ang + 0.55) / 0.2) ** 2) * 0.55)[..., None]
            over(img, np.clip(col, 0, 1), cover(d))
            # 金の 輪・だい・あたま
            for yy, hw, hh in ((ground - 12, 22, 12), (ground - 30, 16, 6), (ground - 190, 16, 5), (top_y + 8, 17, 8), (top_y - 6, 23, 7)):
                gold(img, rbox(X, Y, px, yy, hw, hh, min(hh, 5)), Y, yy - hh, yy + hh, min(hh, 6), 0.9, 1.6)
            rr = np.sqrt((X - px) ** 2 + (Y - (top_y - 27)) ** 2)
            over(img, rgb("#5a3200"), cover(rr - 17.6))
            sph = np.sqrt(np.maximum(0, 1 - (rr / 16) ** 2)) * 16
            over(img, relight(sph, ramp(np.clip((Y - top_y + 43) / 32, 0, 1), GOLD), 1.0, 30, 0.55), cover(rr - 16))
        # 上の リボン看板（まんなかが もりあがる）
        def band(y_mid, half_h, grow=0.0):
            curve = y_mid + ((X - c) / 150) ** 2 * 46
            return np.maximum(np.abs(Y - curve) - half_h - grow, np.abs(X - c) - 150 - grow), curve

        d, curve = band(ground - 406, 34)
        over(img, rgb("#000000"), cover(np.maximum(np.abs(Y - curve - 8) - 38, np.abs(X - c) - 152)) * 0.25)
        gold(img, d - 7, Y - ((X - c) / 150) ** 2 * 46, ground - 447, ground - 365, 5, 0.9, 1.8)
        v = np.clip((Y - curve + 34) / 68, 0, 1)
        base = ramp(v, [(0, "#ff6a7e"), (0.35, "#f02a4c"), (1, "#a40a30")])
        fold = 0.07 * np.sin((X - c) / 26 * math.pi)
        over(img, np.clip(base + fold[..., None] * 0.7, 0, 1), cover(d))
        over(img, rgb("#ffffff"), cover(np.maximum(np.abs(Y - curve + 22) - 4.5, np.abs(X - c) - 140)) * 0.26)
        # 電球
        for i in range(-7, 8):
            bx = c + i * 20.5
            for off in (-37.5, 37.5):
                by = ground - 406 + ((bx - c) / 150) ** 2 * 46 + off
                rr = np.sqrt((X - bx) ** 2 + (Y - by) ** 2)
                over(img, rgb("#fff6c0"), np.exp(-(rr / 6) ** 2) * 0.6)
                over(img, rgb("#ffffff"), cover(rr - 3))
        # てっぺんの 大きな 星
        sy = ground - 445
        d = star(X, Y, c, sy, 30, 14.5) - 1.5
        over(img, rgb("#fff2a0"), np.exp(-(np.maximum(d, 0) / 9) ** 2) * 0.6)
        gold(img, d, Y, sy - 28, sy + 26, 9, 1.0, 2.2)
        return img

    # ------------------------------------------------------------ トロフィー
    def trophy_frame(yaw):
        W, H = TROPHY_W, TROPHY_H

        def sdf(p):
            q = B.rot(p, yaw, 0.12)
            x, y, z = q[:, 0], q[:, 1], q[:, 2]
            r = np.sqrt(x * x + z * z)
            # うつわ: 下が すぼまる 回転体（内がわは くりぬく）
            t = np.clip((y - 2) / 40, 0, 1)
            rad = 9 + 22 * np.sqrt(t) + 3 * np.clip((t - 0.8) * 5, 0, 1)
            cup = np.maximum((r - rad) * 0.7, np.maximum(2 - y, y - 42))
            hollow = np.maximum((r - rad + 4) * 0.7, 16 - y)
            cup = np.maximum(cup, -hollow)
            rim = np.sqrt((r - 33) ** 2 + (y - 42) ** 2) - 3
            stem = B.cyl_y(q, -8, 12, 5.5, 2)
            knob = np.sqrt(r * r + ((y + 6) * 1.4) ** 2) - 10
            foot = B.cyl_y(q, -22, 4, 17, 2.5)
            base = B.cyl_y(q, -36, 11, 25, 3)
            plate = B.cyl_y(q, -36, 6, 26.2, 2)
            # とって（りょうがわの わ）
            hx = np.abs(x) - 30
            handle = np.sqrt((np.sqrt(hx * hx + (y - 25) ** 2) - 12.5) ** 2 + z * z) - 3.4
            handle = np.maximum(handle, 27 - np.abs(x))
            return B.union([(cup, 0), (rim, 0), (stem, 0), (knob, 0), (foot, 0), (base, 1), (plate, 0), (handle, 0)])

        hit, pos, n, mat, ao, edge = B.march(W, H, W / 2, 60, sdf, depth=100, steps=120)
        col = np.zeros((len(pos), 3), np.float32)
        for k, kw in ((0, dict(base=rgb("#ffd83a"), spec=1.0, power=30, metal=0.34, rim=0.55, rimc="#fff8d0", amb=0.92)),
                      (1, dict(base=rgb("#3a2a9a"), spec=0.8, power=30, metal=0.15, rim=0.5, rimc="#a0b0ff", amb=0.6))):
            s = mat == k
            if s.any():
                col[s] = B.shade(n[s], ao[s], **kw)
        img = B.paint3d(W, H, hit, edge, col)
        img = B.outline(img, "#4a2600", 1.6)
        # 赤い 星の ほうせき（回転に あわせて よこへ）
        X, Y = grid(W, H)
        sx = W / 2 + math.sin(-yaw) * 24
        d = star(X, Y, sx, 34, 11, 5.2)
        d = np.where(np.abs(X - sx) < 20, d, 10)
        over(img, rgb("#7a0a1e"), cover(d - 1.5))
        over(img, relight(bevel(d, 4), rgb("#ff2a4e"), 1.0, 20, 0.66), cover(d))
        return img

    # ------------------------------------------------------------ 風船
    def balloon(light, base, dark):
        W, H = BALLOON_W, BALLOON_H
        X, Y = grid(W, H)
        img = blank(W, H)
        cx, cy = W / 2, 25
        taper = 1 - 0.22 * np.clip((Y - cy) / 24, 0, 1)
        d = (np.sqrt(((X - cx) / (19 * taper)) ** 2 + ((Y - cy) / 23) ** 2) - 1) * 19
        knot = np.maximum(np.abs(X - cx) - (Y - 45) * 0.7, np.maximum(45 - Y, Y - 54))
        over(img, rgb(dark) * 0.6, cover(np.minimum(d, knot) - 1.2))
        over(img, rgb(base), cover(knot))
        sph = np.sqrt(np.maximum(0, 1 - np.clip(d / 19 + 1, 0, 1) ** 2)) * 19
        col = ramp(np.clip(((X - cx) * 0.5 + (Y - cy)) / 46 + 0.5, 0, 1), [(0, light), (0.45, base), (1, dark)])
        over(img, relight(sph, col, 0.35, 20, 0.75), cover(d))
        over(img, rgb("#ffffff"), np.exp(-((((X - cx + 7) / 4.2) ** 2 + ((Y - cy + 9) / 6.5) ** 2) ** 2)) * 0.85)
        over(img, rgb(light), np.exp(-((d + 3) / 1.6) ** 2) * np.clip((X - cx + Y - cy) / 24, 0, 1) * 0.7)
        return img

    yield "goal_podium", [podium()], PODIUM_W, PODIUM_H, 94
    yield "goal_arch", [arch()], ARCH_W, ARCH_H, 92
    yield "goal_trophy", [trophy_frame(math.radians(a)) for a in np.linspace(-34, 34, 13)], TROPHY_W, TROPHY_H, 92
    colors = (("#ffb0c0", "#ff3b6a", "#b8083c"), ("#c0f0ff", "#2ab4ff", "#0a5ab8"), ("#fff4b0", "#ffcc1a", "#d07800"), ("#d8ffb8", "#5cd040", "#1c8020"))
    yield "goal_balloons", [balloon(*c) for c in colors], BALLOON_W, BALLOON_H, 92
