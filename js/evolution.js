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
    if (count !== 20 && count !== 50) return;
    const h = game.hero, evo = h.evolution;
    const rank = evo.rank = count === 20 ? 1 : 2;
    const form = forms[evo.id], color = form[2];
    const y = h.y - h.h / 2;
    // へんしんシーン（せかいは とまる）。効果音は シーンの ヤマに あわせて 中で ならす
    if (game.show) game.show.cancel();
    game.show = EvolutionShow.create(game, { rank, color, name: form[rank-1] + ((rank === 1 ? !['05', '10'].includes(evo.id) : ['04', '16'].includes(evo.id)) ? 'マッチョ' : ''), accent: accents[evo.id], sheets: evo.sheets, voice: `evo_${evo.id}_${rank}` });
    // シーンが おわって せかいが うごきだしたら あしもとで もう ひとかがやき
    game.fx.ring(h.x, y, color, 20, 145, .55, 9);
    game.fx.flash(h.x, y, '#fff4ad', 160, .32);
    game.fx.sparkle(h.x, y, 28, color, 320);
    if (rank === 2) game.fx.ring(h.x, y, '#fff8dc', 54, 190, .7, 6);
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
