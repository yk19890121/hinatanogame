'use strict';
/* =========================================================
   しんか・メガシンカの へんしんシーン
   せかいを とめて、ヒーローを まんなかに 大きく うつす:
   ためる（まほうじん・ひかりの はしら・すいこまれる つぶ）→ はじける → 新しい すがた ＋ 大きな もじ → もとの ばしょへ
   game.js が update / draw を よぶ。音の ヤマは se_design.py の 合成に あわせて ある
   ========================================================= */
const EvolutionShow = (() => {
  const CFG = {
    1: { burst: 0.75, sfxAt: 0.55, out: 2.6, end: 3.0, scale: 2.55, title: 'しんか！', size: 118 },
    2: { burst: 1.25, sfxAt: 0.57, out: 3.6, end: 4.05, scale: 2.6, title: 'メガシンカ！！', size: 122, beats: [0.91, 1.07] },
  };
  const RAINBOW = ['#ff5a6e', '#ffa62a', '#ffe23a', '#5ce06a', '#38c8ff', '#8a7aff', '#ff6ad8'];
  const FEET = 698; // まんなかに 立つ ときの あしもと
  const BOX = 440;  // すがた 1まいぶんの 下がき（ヒーローの 大きさ 1 のとき）

  const clamp01 = (v) => Math.max(0, Math.min(1, v));

  // すがたを 下がきに かく → 白い かげえも つくる
  function figure(paint) {
    const c = makeCanvas(BOX * 2, BOX * 2);
    const x = c.getContext('2d');
    x.scale(2, 2);
    x.translate(BOX / 2, BOX * 0.8);
    x.imageSmoothingQuality = 'high';
    if (!paint(x)) return null;
    const w = makeCanvas(BOX * 2, BOX * 2);
    const y = w.getContext('2d');
    y.drawImage(c, 0, 0);
    y.globalCompositeOperation = 'source-in';
    y.fillStyle = '#ffffff';
    y.fillRect(0, 0, w.width, w.height);
    return { img: c, white: w };
  }

  // Evolution.draw と おなじ 大きさ・きじゅんてんで、原画の 1コマを 大きく かく（原画は 2ばいで のこす）
  function formCell(sheet, rank, i) {
    if (!sheet || !sheet.img.complete || !sheet.img.naturalWidth) return null;
    const [sx, sy, w, h] = sheet.rects[i];
    const scale = (rank === 2 ? 164 : 154) / sheet.rects[0][3];
    const anchor = i === 15 ? 0.5 : 0.53;
    return figure((x) => {
      x.scale(scale, scale);
      x.drawImage(sheet.img, sx, sy, w, h, -w * anchor, -h, w, h);
      return true;
    });
  }

  const normalHero = () => figure((x) => Sprites.draw(x, 'hero', HERO_ANIM.idle.frames[0], 0, 0, HERO_SPRITE_S, false));

  // 大きな もじは さきに 1まい つくって おく
  function titleImage(text, size, rainbow) {
    const pad = size * 0.6;
    const probe = makeCanvas(8, 8).getContext('2d');
    probe.font = `900 ${size}px ${FONT}`;
    const w = Math.ceil(probe.measureText(text).width + pad * 2), h = Math.ceil(size * 1.9);
    const c = makeCanvas(w * 2, h * 2);
    const x = c.getContext('2d');
    x.scale(2, 2);
    x.font = `900 ${size}px ${FONT}`;
    x.textAlign = 'center';
    x.textBaseline = 'middle';
    x.lineJoin = 'round';
    const cx = w / 2, cy = h / 2;
    const stroke = (lw, style, dy = 0) => {
      x.lineWidth = size * lw;
      x.strokeStyle = style;
      x.strokeText(text, cx, cy + dy);
    };
    let glow = 'rgba(255,230,120,0.22)';
    if (rainbow) {
      glow = x.createLinearGradient(pad, 0, w - pad, 0);
      RAINBOW.forEach((col, i) => glow.addColorStop(i / (RAINBOW.length - 1), col));
    }
    x.globalAlpha = rainbow ? 0.55 : 1;
    stroke(0.52, glow);
    x.globalAlpha = 1;
    stroke(0.34, '#2a0e5e', size * 0.07); // かげ
    stroke(0.32, '#3c1680');
    stroke(0.18, '#ffffff');
    stroke(0.07, '#c85a00');
    const g = x.createLinearGradient(0, cy - size * 0.5, 0, cy + size * 0.5);
    g.addColorStop(0, '#fffbd0');
    g.addColorStop(0.45, '#ffe23a');
    g.addColorStop(0.52, '#ffb000');
    g.addColorStop(1, '#ff6a00');
    x.fillStyle = g;
    x.fillText(text, cx, cy);
    return { c, w, h };
  }

  // なまえの リボン
  function ribbonImage(text, color) {
    const size = 58;
    const probe = makeCanvas(8, 8).getContext('2d');
    probe.font = `900 ${size}px ${FONT}`;
    const tw = probe.measureText(text).width, w = Math.ceil(tw + 230), h = 118;
    const c = makeCanvas(w * 2, h * 2);
    const x = c.getContext('2d');
    x.scale(2, 2);
    const shape = (x0, x1, y0, y1, notch) => {
      x.beginPath();
      x.moveTo(x0, y0);
      x.lineTo(x1, y0);
      x.lineTo(x1 - notch, (y0 + y1) / 2);
      x.lineTo(x1, y1);
      x.lineTo(x0, y1);
      x.lineTo(x0 + notch, (y0 + y1) / 2);
      x.closePath();
    };
    x.lineJoin = 'round';
    x.lineWidth = 6;
    x.strokeStyle = '#ffd24a';
    // うしろの はし
    shape(6, w - 6, 34, 104, 30);
    x.fillStyle = mix(color, '#14063a', 0.62);
    x.fill();
    x.stroke();
    // まえの おび
    const g = x.createLinearGradient(0, 14, 0, 90);
    g.addColorStop(0, mix(color, '#ffffff', 0.35));
    g.addColorStop(0.5, mix(color, '#3a1080', 0.3));
    g.addColorStop(1, mix(color, '#14063a', 0.55));
    rrect(x, 52, 12, w - 104, 76, 16);
    x.fillStyle = g;
    x.fill();
    x.stroke();
    x.fillStyle = 'rgba(255,255,255,0.22)';
    rrect(x, 62, 18, w - 124, 24, 12);
    x.fill();
    outlinedText(x, text, w / 2, 52, size, '#ffffff', '#2a0e5e', 0.2);
    for (const sx of [78, w - 78]) {
      x.fillStyle = '#ffe23a';
      starPath(x, sx, 50, 17, 7.5, 5);
      x.fill();
    }
    return { c, w, h };
  }

  function create(game, o) {
    const cfg = CFG[o.rank], mega = o.rank === 2;
    const hero = game.hero;
    const from = { x: hero.x - game.camX, y: hero.y };
    const before = (mega && formCell(o.sheets[0], 1, 12)) || normalHero();
    const sheet = o.sheets[o.rank - 1];
    let open = null, flex = null;
    const after = () => {
      open = open || formCell(sheet, o.rank, 11);
      flex = flex || formCell(sheet, o.rank, 15);
    };
    after();
    const title = titleImage(cfg.title, cfg.size, mega);
    const ribbon = ribbonImage(o.name, o.color);
    const parts = []; // { x, y, vx, vy, g, life, max, size, color, type, rot, vr }
    const twinkles = Array.from({ length: mega ? 26 : 16 }, (_, i) => ({
      a: (i / (mega ? 26 : 16)) * TAU + Math.random() * 0.5, r: 170 + Math.random() * 250, p: Math.random() * TAU, s: 8 + Math.random() * 14,
    }));
    let t = 0, burst = false, sfx = false, beat = 0, flash = 0, shake = 0, emit = 0, bolts = [], boltT = 0;
    document.body.classList.add('evolving');
    Sound.play('power');

    const add = (p) => { if (parts.length < 420) parts.push(p); };
    const spray = (cx, cy, n, spd) => {
      for (let i = 0; i < n; i++) {
        const a = Math.random() * TAU, s = spd * (0.25 + Math.random() * 0.75), life = 0.7 + Math.random() * 0.8;
        const star = i % 3 === 0;
        add({ type: star ? 'star' : 'spark', x: cx, y: cy, vx: Math.cos(a) * s, vy: Math.sin(a) * s, g: star ? 260 : 120, drag: 1.7, life, max: life,
          size: star ? 9 + Math.random() * 15 : 3 + Math.random() * 6, color: mega ? RAINBOW[i % RAINBOW.length] : i % 2 ? o.color : '#ffe95a', rot: Math.random() * TAU, vr: (Math.random() - 0.5) * 9 });
      }
    };
    const confetti = (cx, cy, n) => {
      for (let i = 0; i < n; i++) {
        const a = -Math.PI / 2 + (Math.random() - 0.5) * 2.4, s = 420 + Math.random() * 760, life = 1.6 + Math.random() * 1.2;
        add({ type: 'confetti', x: cx, y: cy, vx: Math.cos(a) * s, vy: Math.sin(a) * s, g: 820, drag: 1.6, life, max: life, size: 9 + Math.random() * 9, color: RAINBOW[i % RAINBOW.length], rot: Math.random() * TAU, vr: (Math.random() - 0.5) * 16 });
      }
    };

    function update(dt) {
      t += dt;
      flash = Math.max(0, flash - dt * 3.2);
      shake = damp(shake, 0, 6, dt);
      if (!sfx && t >= cfg.sfxAt) {
        sfx = true;
        MediaAudio.Sfx.play(mega ? 'mega_evolve' : 'evolve');
        MediaAudio.Sfx.play('evo_' + o.accent);
      }
      if (cfg.beats && beat < cfg.beats.length && t >= cfg.beats[beat]) {
        beat++;
        shake = 16; // ちかちか させすぎない（しろく ひかるのは はじける 1かいだけ）
      }
      if (!burst && t >= cfg.burst) {
        burst = true;
        after();
        flash = 0.8;
        shake = mega ? 34 : 18;
        MediaAudio.Voice.line(o.voice);
        const W = game.viewW;
        spray(W / 2, FEET - 180, mega ? 170 : 90, mega ? 1150 : 850);
        confetti(W / 2, FEET - 150, mega ? 110 : 46);
        if (mega) {
          confetti(W * 0.08, FEET + 80, 40);
          confetti(W * 0.92, FEET + 80, 40);
        }
      }
      const W = game.viewW, cx = W / 2;
      emit += dt;
      while (emit > 1 / 60) {
        emit -= 1 / 60;
        if (!burst) { // すいこまれる つぶ
          for (let i = 0; i < (mega ? 4 : 2); i++) {
            const a = Math.random() * TAU, r = 330 + Math.random() * 320, life = 0.34;
            const x = cx + Math.cos(a) * r, y = FEET - 170 + Math.sin(a) * r;
            add({ type: 'streak', x, y, vx: (cx - x) / life, vy: (FEET - 170 - y) / life, g: 0, drag: 0, life, max: life, size: 2.5 + Math.random() * 3.5, color: mega ? RAINBOW[(Math.random() * 7) | 0] : Math.random() < 0.5 ? o.color : '#fff6c0' });
          }
        } else if (t < cfg.out) { // たちのぼる オーラ
          for (let i = 0; i < (mega ? 3 : 2); i++) {
            const life = 0.55 + Math.random() * 0.45;
            add({ type: 'aura', x: cx + (Math.random() - 0.5) * 300, y: FEET - Math.random() * 90, vx: (Math.random() - 0.5) * 60, vy: -260 - Math.random() * 300, g: 0, drag: 0.6, life, max: life, size: 14 + Math.random() * 26, color: mega && Math.random() < 0.4 ? '#ffe95a' : o.color });
          }
          if (mega && Math.random() < 0.5) { // ふってくる 金の ほし
            const life = 1.5;
            add({ type: 'star', x: Math.random() * W, y: -20, vx: (Math.random() - 0.5) * 60, vy: 260 + Math.random() * 220, g: 60, drag: 0, life, max: life, size: 8 + Math.random() * 12, color: '#ffe23a', rot: Math.random() * TAU, vr: (Math.random() - 0.5) * 6 });
          }
        }
      }
      for (let i = parts.length - 1; i >= 0; i--) {
        const p = parts[i];
        p.life -= dt;
        if (p.life <= 0) {
          parts[i] = parts[parts.length - 1];
          parts.pop();
          continue;
        }
        if (p.drag) {
          const d = Math.exp(-p.drag * dt);
          p.vx *= d;
          p.vy *= d;
        }
        p.vy += p.g * dt;
        p.x += p.vx * dt;
        p.y += p.vy * dt;
        if (p.vr) p.rot += p.vr * dt;
      }
      boltT -= dt;
      if (mega && boltT <= 0) { // いなずま
        boltT = 0.11;
        bolts = !burst && t > 0.25 ? [0, 1, 2].map(() => {
          let x = cx + (Math.random() - 0.5) * 900, y = -20;
          const pts = [[x, y]];
          for (let k = 1; k <= 8; k++) {
            x += (cx - x) / (9 - k) + (Math.random() - 0.5) * 90;
            y += (FEET - 200 - y) / (9 - k);
            pts.push([x, y]);
          }
          return pts;
        }) : [];
      }
      if (t >= cfg.end) {
        done();
        return true;
      }
      return false;
    }

    function done() { document.body.classList.remove('evolving'); }

    function rays(ctx, cx, cy, n, rot, color, alpha, width, R = 1700) {
      ctx.globalAlpha = alpha;
      for (let i = 0; i < n; i++) {
        const a = rot + (i / n) * TAU;
        ctx.fillStyle = Array.isArray(color) ? color[i % color.length] : color;
        ctx.beginPath();
        ctx.moveTo(cx, cy);
        ctx.lineTo(cx + Math.cos(a - width) * R, cy + Math.sin(a - width) * R);
        ctx.lineTo(cx + Math.cos(a + width) * R, cy + Math.sin(a + width) * R);
        ctx.fill();
      }
    }

    function glow(ctx, color, x, y, rx, ry, alpha) {
      ctx.globalAlpha = clamp01(alpha);
      ctx.drawImage(Assets.glow(color), x - rx, y - ry, rx * 2, ry * 2);
    }

    // あしもとの まほうじん
    function circle(ctx, cx, r, rot, alpha) {
      ctx.save();
      ctx.translate(cx, FEET - 4);
      ctx.scale(1, 0.27);
      ctx.globalAlpha = alpha;
      ctx.strokeStyle = o.color;
      ctx.lineWidth = 14;
      for (const [k, w] of [[1, 14], [0.78, 6], [0.42, 5]]) {
        ctx.lineWidth = w;
        ctx.beginPath();
        ctx.arc(0, 0, r * k, 0, TAU);
        ctx.stroke();
      }
      ctx.strokeStyle = '#fff6c0';
      ctx.lineWidth = 6;
      for (const dir of [1, -1]) {
        ctx.beginPath();
        for (let i = 0; i <= 3; i++) {
          const a = rot * dir + (i / 3) * TAU + (dir < 0 ? Math.PI / 3 : 0);
          ctx.lineTo(Math.cos(a) * r * 0.78, Math.sin(a) * r * 0.78);
        }
        ctx.stroke();
      }
      ctx.setLineDash([10, 26]);
      ctx.lineDashOffset = -rot * 120;
      ctx.lineWidth = 18;
      ctx.beginPath();
      ctx.arc(0, 0, r * 0.89, 0, TAU);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.restore();
    }

    function drawFigure(ctx, f, x, y, s, white, sy = 1) {
      if (!f) return;
      const w = BOX * s, h = BOX * s * sy;
      if (white < 1) ctx.drawImage(f.img, x - w / 2, y - h * 0.8, w, h);
      if (white > 0) {
        const a = ctx.globalAlpha;
        ctx.globalAlpha = a * white;
        ctx.drawImage(f.white, x - w / 2, y - h * 0.8, w, h);
        ctx.globalAlpha = a;
      }
    }

    function draw(ctx, W) {
      const enter = Ease.outCubic(clamp01(t / 0.35));
      const leave = Ease.inOutSine(clamp01((t - cfg.out) / (cfg.end - cfg.out)));
      const vis = enter * (1 - leave);
      const k = enter * (1 - leave);
      const cx = W / 2;
      const hx = lerp(from.x, cx, k), hy = lerp(from.y, FEET, k), hs = lerp(1, cfg.scale, k);
      const cy = FEET - 190;
      const since = t - cfg.burst;
      ctx.save();
      ctx.globalAlpha = 0.86 * vis;
      const bg = ctx.createRadialGradient(cx, cy, 40, cx, cy, Math.max(W, VIEW_H) * 0.7);
      bg.addColorStop(0, mix(o.color, '#1a0850', burst ? 0.45 : 0.75));
      bg.addColorStop(0.55, '#170a48');
      bg.addColorStop(1, '#05021a');
      ctx.fillStyle = bg;
      ctx.fillRect(0, 0, W, VIEW_H);
      if (shake > 0.3) ctx.translate((Math.random() * 2 - 1) * shake, (Math.random() * 2 - 1) * shake * 0.7);
      ctx.globalCompositeOperation = 'lighter';
      if (burst) {
        const open_ = Ease.outCubic(clamp01(since / 0.4));
        rays(ctx, cx, cy, 16, t * 0.55, mega ? RAINBOW : o.color, 0.2 * open_ * vis, 0.085, 1700 * open_);
        rays(ctx, cx, cy, mega ? 24 : 16, -t * 0.32, '#fff2b0', (mega ? 0.16 : 0.13) * open_ * vis, 0.03, 1500 * open_);
        glow(ctx, o.color, cx, cy, 460, 420, 0.8 * vis);
        glow(ctx, '#fff6c0', cx, cy, 250, 260, (0.45 + 0.1 * Math.sin(t * 9)) * vis);
      } else {
        const p = clamp01(t / cfg.burst);
        rays(ctx, cx, cy, 12, t * 2.2, o.color, 0.12 * p * vis, 0.05);
        glow(ctx, o.color, cx, cy, 140 + 260 * p, 140 + 260 * p, (0.35 + 0.6 * p) * vis);
        // ひかりの はしら
        const pw = 30 + 190 * p * p + Math.sin(t * 40) * 6;
        const g = ctx.createLinearGradient(cx - pw, 0, cx + pw, 0);
        g.addColorStop(0, 'rgba(255,255,255,0)');
        g.addColorStop(0.5, 'rgba(255,250,210,0.9)');
        g.addColorStop(1, 'rgba(255,255,255,0)');
        ctx.globalAlpha = p * vis;
        ctx.fillStyle = g;
        ctx.fillRect(cx - pw, 0, pw * 2, FEET);
        // すぼまる わ
        ctx.strokeStyle = '#fff6c0';
        for (let i = 0; i < 3; i++) {
          const q = (t * 2.6 + i / 3) % 1;
          ctx.globalAlpha = q * vis * 0.8;
          ctx.lineWidth = 3 + q * 8;
          ctx.beginPath();
          ctx.arc(cx, cy, 470 * (1 - q) + 40, 0, TAU);
          ctx.stroke();
        }
      }
      circle(ctx, cx, 260 * Math.min(1, t / 0.3), t * (burst ? 0.8 : 3), vis * 0.95);
      ctx.globalCompositeOperation = 'lighter';
      // いなずま
      for (const pts of bolts) {
        for (const [w, col, a] of [[16, o.color, 0.45], [5, '#ffffff', 0.95]]) {
          ctx.globalAlpha = a * vis;
          ctx.strokeStyle = col;
          ctx.lineWidth = w;
          ctx.lineJoin = 'round';
          ctx.beginPath();
          pts.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
          ctx.stroke();
        }
      }
      // はじける わ
      if (burst) {
        for (let i = 0; i < (mega ? 5 : 3); i++) {
          const q = (since - i * 0.11) / 0.65;
          if (q <= 0 || q >= 1) continue;
          ctx.globalAlpha = (1 - q) * vis;
          ctx.strokeStyle = mega ? RAINBOW[(i * 2) % 7] : i % 2 ? '#fff6c0' : o.color;
          ctx.lineWidth = 34 * (1 - q) + 3;
          ctx.beginPath();
          ctx.arc(cx, cy, 40 + Ease.outCubic(q) * (720 + i * 60), 0, TAU);
          ctx.stroke();
        }
      }
      // うしろの つぶ
      for (const p of parts) {
        const q = p.life / p.max;
        if (p.type === 'aura') glow(ctx, p.color, p.x, p.y, p.size * q * 1.6, p.size * q * 2.6, q * vis);
        else if (p.type === 'streak') {
          ctx.globalAlpha = (1 - q * 0.4) * vis;
          ctx.strokeStyle = p.color;
          ctx.lineWidth = p.size;
          ctx.beginPath();
          ctx.moveTo(p.x, p.y);
          ctx.lineTo(p.x - p.vx * 0.06, p.y - p.vy * 0.06);
          ctx.stroke();
        }
      }
      ctx.globalCompositeOperation = 'source-over';
      // ヒーロー
      ctx.globalAlpha = 1;
      if (!burst) {
        const p = clamp01(t / cfg.burst);
        const tremble = p * p * 9;
        const white = clamp01((p - 0.25) / 0.6) * (p > 0.82 ? 1 : 0.75 + 0.25 * Math.sin(t * 14));
        const squash = 1 - 0.07 * Math.sin(p * Math.PI * 5) * p;
        drawFigure(ctx, before, hx + (Math.random() - 0.5) * tremble, hy, hs * (1 + 0.08 * p), white, squash);
      } else {
        const pop = 0.55 + 0.45 * Ease.outBack(clamp01(since / 0.38));
        const pose = since < 0.34 ? open : flex;
        const breathe = 1 + Math.sin(t * 7) * 0.012;
        const bounce = since < 0.34 ? -Math.sin(clamp01(since / 0.34) * Math.PI) * 46 : 0;
        const f = pose || before;
        // ふちの ひかり
        ctx.globalCompositeOperation = 'lighter';
        ctx.globalAlpha = (0.3 + 0.15 * Math.sin(t * 10)) * vis;
        drawFigure(ctx, f, hx, hy + bounce + 6, hs * pop * 1.07, 1);
        ctx.globalCompositeOperation = 'source-over';
        ctx.globalAlpha = 1 - leave * leave;
        drawFigure(ctx, f, hx, hy + bounce, hs * pop * breathe, clamp01(1 - since / 0.3));
      }
      // まえの つぶ
      for (const p of parts) {
        const q = p.life / p.max;
        if (p.type === 'star') {
          ctx.globalAlpha = Math.min(1, q * 2.5) * (1 - leave);
          ctx.fillStyle = p.color;
          starPath(ctx, p.x, p.y, p.size, p.size * 0.45, 5, p.rot);
          ctx.fill();
        } else if (p.type === 'confetti') {
          ctx.globalAlpha = Math.min(1, q * 3) * (1 - leave);
          ctx.save();
          ctx.translate(p.x, p.y);
          ctx.rotate(p.rot);
          ctx.scale(1, Math.cos(p.rot * 2.3));
          ctx.fillStyle = p.color;
          ctx.fillRect(-p.size / 2, -p.size / 3, p.size, p.size * 0.66);
          ctx.restore();
        } else if (p.type === 'spark') {
          ctx.globalCompositeOperation = 'lighter';
          glow(ctx, p.color, p.x, p.y, p.size * 4, p.size * 4, q * vis);
          ctx.globalCompositeOperation = 'source-over';
        }
      }
      if (burst) {
        // まわりの キラキラ
        ctx.globalCompositeOperation = 'lighter';
        ctx.fillStyle = '#ffffff';
        for (const s of twinkles) {
          const a = Math.max(0, Math.sin(t * 7 + s.p));
          ctx.globalAlpha = a * vis;
          starPath(ctx, cx + Math.cos(s.a) * s.r * 1.35, cy + Math.sin(s.a) * s.r * 0.85, s.s * (0.6 + a), s.s * 0.14, 4, 0);
          ctx.fill();
        }
        ctx.globalCompositeOperation = 'source-over';
        // 大きな もじ
        const fit = Math.min(1, (W - 40) / title.w);
        const q = clamp01(since / 0.3);
        const ts = fit * (q < 1 ? lerp(3.2, 1, Ease.outCubic(q)) : 1 + Math.sin(t * 8) * 0.025);
        ctx.globalAlpha = q * (1 - leave);
        ctx.save();
        ctx.translate(cx, 112 - leave * 60);
        ctx.rotate(mega ? Math.sin(t * 5) * 0.018 : 0);
        ctx.scale(ts, ts);
        ctx.drawImage(title.c, -title.w / 2, -title.h / 2, title.w, title.h);
        ctx.restore();
        const r = clamp01((since - 0.32) / 0.35);
        if (r > 0) {
          const rs = Math.min(1, (W - 40) / ribbon.w) * Ease.outBack(r);
          ctx.globalAlpha = Math.min(1, r * 2) * (1 - leave);
          ctx.drawImage(ribbon.c, cx - ribbon.w * rs / 2, 230 - ribbon.h * rs / 2 - leave * 40, ribbon.w * rs, ribbon.h * rs);
        }
      }
      if (flash > 0) {
        ctx.globalAlpha = clamp01(flash) * (1 - leave);
        ctx.fillStyle = '#ffffff';
        ctx.fillRect(-60, -60, W + 120, VIEW_H + 120);
      }
      ctx.restore();
    }

    return { update, draw, cancel: done };
  }

  return { create };
})();
