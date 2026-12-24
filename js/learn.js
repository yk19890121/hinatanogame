'use strict';
// コースは 4つの道中の壁と、ボスの3問で1ステージ。
const Learn = (() => {
  const modes = {
    seasons: { name: 'きせつ', levels: 5, icon: '🌸' },
    flags: { name: 'こっき', levels: 7, icon: '🇯🇵' },
    pieces: { name: 'かたちを わけよう', levels: 3, icon: '🧩' },
    blocks: { name: 'つみきを かぞえよう', levels: 3, icon: '🧱' },
    space: { name: 'うちゅう', levels: 1, icon: '🪐' },
    odd: { name: 'なかまはずれ', levels: 5, icon: '🍎' },
    heritage: { name: 'せかいいさん', levels: 6, icon: '🗻' },
  };
  const root = new URL('content/learn/', document.baseURI);
  const catalogs = new Map();

  function validate(pack, mode) {
    if (pack.mode !== mode || pack.version !== 1 || pack.stages.length !== modes[mode].levels * 4)
      throw Error('catalog: ' + mode);
    const byId = new Map();
    for (const q of pack.questions) {
      const n = mode === 'odd' ? 5 : 4;
      if (q.mode !== mode || !q.uid || byId.has(q.uid) || !q.text ||
          q.choices.length !== n || new Set(q.choices.map(c => c.id)).size !== n ||
          !q.choices.some(c => c.id === q.answerId) ||
          q.choices.some(c => typeof c.id !== 'string' || (mode !== 'pieces' && !c.text) ||
            (['pieces', 'heritage'].includes(mode) && !c.image)) ||
          (mode !== 'odd' && !q.image) || (mode === 'seasons' && (!q.rect || !q.caption)) ||
          (['pieces', 'blocks'].includes(mode) && !q.solution) ||
          (mode === 'blocks' && q.layerCounts.reduce((a,b) => a+b, 0) !== Number(q.choices.find(c => c.id === q.answerId).text)))
        throw Error('question: ' + q.uid);
      byId.set(q.uid, q);
    }
    const stages = new Map();
    for (const s of pack.stages) {
      const key = s.level + '-' + s.stage;
      if (stages.has(key) || s.questions.length !== 7 || new Set(s.questions).size !== 7 ||
          s.questions.some(id => !byId.has(id))) throw Error('stage: ' + key);
      stages.set(key, s.questions.map(id => byId.get(id)));
    }
    return stages;
  }

  // この面の絵だけを保持。全ての解説も読み終えてから走り始める。
  async function load(mode, lv, i, signal) {
    if (!catalogs.has(mode)) {
      const r = await fetch(new URL('catalog/' + mode + '.json' + (mode === 'seasons' ? '?v=2' : ''), root), { signal });
      if (!r.ok) throw Error('HTTP ' + r.status);
      catalogs.set(mode, validate(await r.json(), mode));
    }
    const questions = catalogs.get(mode).get(lv + '-' + (i + 1));
    if (!questions) throw Error('missing stage');
    const paths = new Set(questions.flatMap(q => [q.image, q.solution, ...q.choices.map(c => c.image)]).filter(Boolean));
    const images = new Map();
    await Promise.all([...paths].map(async path => {
      const img = new Image();
      img.src = new URL(path, root);
      await img.decode();
      if (!signal.aborted) images.set(path, img);
    }));
    return { questions, images };
  }

  // シートの境界をまたぐ絵は教材の輪郭で切り抜く。
  function picture(stage, q) {
    const img = stage.images.get(q.image);
    if (!q.rect) return img.cloneNode();
    const { x, y, w, h, polygon } = q.rect;
    const canvas = document.createElement('canvas');
    const size = canvas.width = canvas.height = Math.max(w, h);
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = '#fff';
    ctx.fillRect(0, 0, size, size);
    ctx.translate(Math.floor((size-w)/2)-x, Math.floor((size-h)/2)-y);
    if (polygon) {
      ctx.beginPath();
      polygon.forEach(([u,v],i) => i ? ctx.lineTo(u,v) : ctx.moveTo(u,v));
      ctx.closePath();
      ctx.clip();
    }
    ctx.drawImage(img,x,y,w,h,x,y,w,h);
    return canvas;
  }
  return { modes, load, picture };
})();
