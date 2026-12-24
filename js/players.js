'use strict';

// ニックネームは表示専用。最初の人は従来のセーブをそのまま使う。
const Players = (() => {
  const subjects = {
    normal: { name: 'さんすう', icon: '➕', levels: 5 },
    word: { name: 'ぶんしょうもんだい', icon: '✏️', levels: 3 },
    kokugo: { name: 'こくご', icon: '📖', levels: 5 },
    ...Learn.modes,
  };
  const icons = ['🦁','🐰','🐼','🐱','🐶','🦖','🐧','🐨'];
  const list = Store.get('players_v1', []);
  const memory = new Map();
  let current, data;
  const key = k => current && current.id !== 1 ? 'p' + current.id + '_' + k : k;
  const get = (k, fallback) => memory.has(key(k)) ? memory.get(key(k)) : Store.get(key(k), fallback);
  function set(k, value) {
    memory.set(key(k), value);
    Store.set(key(k), value);
  }
  function save() { set('activity_v1', data); }
  function register(name, icon) {
    const person = { id: list.length + 1, name, icon };
    list.push(person);
    Store.set('players_v1', list);
    return person;
  }
  function defaults() {
    const ranges = {};
    for (const [id, s] of Object.entries(subjects)) {
      ranges[id] = { enabled: !['heritage','word'].includes(id), min: 1,
        max: id === 'seasons' ? 5 : ['normal','flags','blocks'].includes(id) ? 2 : id === 'odd' ? 3 : 1 };
    }
    return { count: 3, ranges };
  }
  function select(person) {
    current = person;
    data = get('activity_v1', null) || { settings: defaults(), stats: {}, stamps: [], recent: {}, clears: 0 };
  }

  function dateKey(d = new Date()) {
    return [d.getFullYear(), d.getMonth()+1, d.getDate()].map(v => String(v).padStart(2, '0')).join('-');
  }
  function streak() {
    const days = new Set(data.stamps), d = new Date();
    if (!days.has(dateKey(d))) d.setDate(d.getDate()-1);
    let n = 0;
    while (days.has(dateKey(d))) { n++; d.setDate(d.getDate()-1); }
    return n;
  }
  const level = item => item.lv + (item.id === 'word' ? 5 : 0);
  const mode = item => item.id === 'word' ? 'normal' : item.id;
  const subject = game => game.playMode === 'normal' && game.levelNo >= 6 ? 'word' : game.playMode;
  const stageKey = (m, lv, i) => [m, lv, i].join('-');

  // 種類を一巡してから再利用。各種類では未クリア、次に古い順。同順位は抽選。
  function plan(settings, recent) {
    const pools = {};
    for (const [id, range] of Object.entries(settings.ranges)) {
      if (!range.enabled) continue;
      const candidates = pools[id] = [];
      for (let lv=range.min; lv<=range.max; lv++) {
        for (let i=0; i<STAGES.length; i++) candidates.push({ id, lv, i });
      }
    }
    // 以前のセーブで星がある面もクリア済み。日時は不明なので古いものとして扱う。
    const oldStars = {};
    for (const id of Object.keys(pools)) {
      const key = Learn.modes[id] ? 'progressLearn_v1_' + id : id === 'kokugo' ? 'progressKokugo' : 'progress2';
      oldStars[id] = get(key, null)?.stars || {};
    }
    const age = x => recent[stageKey(mode(x), level(x), x.i)] ||
      (oldStars[x.id][level(x) + '-' + (x.i+1)] ? -1 : -2);
    const result = [];
    let last;
    while (result.length < settings.count) {
      const cycle = shuffle(Object.keys(pools));
      if (cycle.length > 1 && cycle[0] === last) cycle.push(cycle.shift());
      for (const id of cycle) {
        const pool = pools[id] = shuffle(pools[id]);
        if (!pool.length) continue;
        pool.sort((a,b) => age(a)-age(b));
        result.push(pool.shift());
        last = id;
        if (result.length === settings.count) break;
      }
      // 例：うちゅうだけを10面。4面すべての後で繰り返す。
      if (Object.values(pools).every(p => !p.length)) {
        if (!result.length) throw Error('empty plan');
        const round = result.slice();
        while (result.length < settings.count) result.push(round[result.length % round.length]);
      }
    }
    return result;
  }
  function today() {
    const date = dateKey();
    if (data.day?.date !== date) {
      data.day = { date, items: plan(data.settings, data.recent), done: 0 };
      save();
    }
    return data.day;
  }
  function configure(settings) {
    data.settings = settings;
    if (!data.day?.done) data.day = null;
    save();
  }
  // 通常の誤答→再挑戦も、最初に答えた1回だけ数える。
  function answer(game, ok) {
    if (!current || (game.kokugo && Kokugo.sample)) return;
    const id = subject(game);
    const row = data.stats[id] ||= { total: 0, first: 0 };
    row.total++;
    if (ok) row.first++;
    save();
  }
  function finish(game) {
    if (!current || (game.kokugo && Kokugo.sample)) return;
    const k = stageKey(game.playMode, game.levelNo, game.stageIdx);
    data.recent[k] = ++data.clears;
    const day = data.day, run = game.daily;
    if (run && day.date === run.date && day.done === run.index) {
      const item = day.items[day.done];
      if (item && stageKey(mode(item), level(item), item.i) === k) {
        day.done++;
        if (day.done === day.items.length && !data.stamps.includes(day.date)) data.stamps.push(day.date);
      }
    }
    save();
  }
  function stars() {
    const keys = ['progress2','progressAdult','progressKokugo', ...Object.keys(Learn.modes).map(id => 'progressLearn_v1_' + id)];
    return keys.reduce((sum,k) => sum + Object.values(get(k, null)?.stars || {}).reduce((a,b) => a + Number(b),0),0);
  }
  return { list, icons, subjects, register, select, get, set, dateKey, streak, today, configure, mode, level, answer, finish, stars,
    get current() { return current; }, get data() { return data; } };
})();
