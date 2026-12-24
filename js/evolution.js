'use strict';

// 1ステージにつき1系統。抽選した2枚だけを先読みし、別のステージには持ち越さない。
const Evolution = (() => {
  const forms = {
    '04': ['ほのお', 'マグマ', '#ff623c'],
    '05': ['パワーアーム', 'ショベルロボ', '#ffbd17'],
    '09': ['たいよう', 'たいようおう', '#ffcf34'],
    '10': ['つきの きし', 'つきの てんし', '#94cbff'],
    '11': ['ドラゴン', 'ドラゴンキング', '#48ee9d'],
    '14': ['タイガー', 'ホワイトタイガー', '#ffaf36'],
    '16': ['うちゅう', 'ぎんが', '#d68bff'],
  };
  const ids = Object.keys(forms);
  // しんかの 音に かさねる 系統ごとの 音
  const accents = { '04': 'fire', '05': 'machine', '09': 'sun', '10': 'moon', '11': 'dragon', '14': 'tiger', '16': 'space' };
  // 元の30コマのタイミングを維持して、4×4の原画を参照する。
  const poses = [
    0,0,0,0,0,0, 2,3,4,5,6,7, 8,8,9,10,13,10,
    11,14,12,0,1,1, 0,1,1,15,15,0,
  ];

  function sheet(key) {
    const img = new Image();
    img.decoding = 'async';
    img.src = 'assets/evolution/' + key + '.webp';
    return { img, rects: EVOLUTION_FRAMES[key] };
  }

  function start() {
    const id = pick(ids);
    return { id, rank: 0, sheets: [sheet(id+'-1'), sheet(id+'-2')] };
  }

  function collect(game) {
    const count = game.stats.db;
    if (count !== 10 && count !== 20) return;
    const h = game.hero, evo = h.evolution;
    const rank = evo.rank = count === 10 ? 1 : 2;
    const form = forms[evo.id], color = form[2];
    const y = h.y - h.h / 2;
    MediaAudio.Sfx.play(rank === 1 ? 'evolve' : 'mega_evolve');
    MediaAudio.Sfx.play('evo_' + accents[evo.id]);
    // おなじ フレームの ダンベル声援より 先に 予約する（声が ある ときは 声援を はぶく）
    MediaAudio.Voice.line(`evo_${evo.id}_${rank}`);
    game.fx.ring(h.x, y, color, 20, 145, .55, 9);
    game.fx.flash(h.x, y, '#fff4ad', 160, .32);
    game.fx.sparkle(h.x, y, 28, color, 320);
    if (rank === 2) game.fx.ring(h.x, y, '#fff8dc', 54, 190, .7, 6);
    game.fx.text(rank === 1 ? 'しんか！' : 'メガシンカ！', h.x, Math.max(150,h.y-185),
      { size: 45, life: 1.4, top:'#fff', bot:color, stroke:'#25144e', vy:-24 });
    game.fx.text(form[rank-1], h.x, Math.max(150,h.y-185)-44,
      { size: 28, life: 1.4, top:'#fff', bot:'#ffec99', stroke:'#25144e', vy:-24 });
  }

  function draw(ctx, h, frame, blink) {
    const evo = h.evolution;
    if (!evo?.rank) return false;
    let sheet = evo.sheets[evo.rank-1];
    // 回線が遅いときも、読み込み済みの姿で走り続ける。
    if (!sheet.img.complete || !sheet.img.naturalWidth) sheet = evo.sheets[0];
    if (!sheet.img.complete || !sheet.img.naturalWidth) return false;
    const i = poses[frame];
    const [x,y,w,height] = sheet.rects[i];
    // 足元が地面に揃うようにする。装備の大きさは当たり判定に影響しない。
    const scale = (evo.rank === 2 ? 164 : 154) / sheet.rects[0][3];
    const anchor = i === 13 ? .41 : i === 15 ? .5 : .53;
    ctx.save();
    ctx.translate(h.x,h.y);
    ctx.scale(h.facing < 0 ? -scale : scale, scale);
    if (blink) ctx.globalAlpha *= .45;
    ctx.drawImage(sheet.img, x,y,w,height,-w*anchor,-height,w,height);
    ctx.restore();
    return true;
  }
  return {start, collect, draw};
})();
