'use strict';
const Family = (() => {
  const $ = id => document.getElementById(id);
  const root = $('scrFamily');
  const subjects = Players.subjects;
  let game, syncMode, syncSettings, soundSettings;
  const node = (tag, cls, text = '') => {
    const el = document.createElement(tag);
    el.className = cls;
    el.textContent = text;
    return el;
  };
  function button(id, label, action, cls = 'family-btn') {
    const b = node('button', cls, label);
    b.type = 'button';
    if (id) b.id = id;
    b.onclick = () => {
      if (!UI.onScreen('family') || !b.isConnected) return;
      Sound.init();
      Sound.play('select');
      action();
    };
    return b;
  }
  function guide(view) {
    const day = Players.data?.day;
    const finished = day && day.done === day.items.length;
    const next = day?.items[day.done]?.id;
    const shortNames = { blocks: 'つみき', pieces: 'かたち', word: 'ぶんしょう' };
    // [ポーズ, ふきだし, セリフの id（content/voice/lines.json。おうちの ひと向けの 設定は 声なし）]
    const [pose, line, voice] = {
      create: ['wave', 'なんて よぼう？', 'g_create'],
      pick: ['wave', 'マークを おしてね！', 'g_pick'],
      home: finished ? ['cheer', 'やったね！', 'g_cheer'] :
        day?.done ? ['show', 'つづきだよ！', 'g_continue'] : ['show', 'あそぼう！', 'g_home'],
      today: finished ? ['star', 'やったね！', 'g_cheer'] :
        ['show', 'つぎは\n' + (shortNames[next] || subjects[next]?.name || '') + '！', 'next_' + next],
      settings: ['think', 'どれに する？'],
      records: ['star', 'がんばったね！', 'g_records'],
    }[view];
    const host = node('div','host ' + pose);
    host.append(node('span','',line));
    return { host, voice };
  }
  function screen(view, title, back) {
    const same = UI.onScreen('family') && root.dataset.view === view; // 月の 切りかえなど では 言いなおさない
    root.dataset.view = view;
    const panel = node('div','family-panel');
    const head = node('div','family-head');
    if (back) head.append(button('familyBack','◀ もどる',back,'family-light'));
    head.append(node('h2','',title));
    if (view === 'create' || view === 'pick') panel.append(node('div','family-logo','マッチョ RUN!!'));
    panel.append(head);
    const { host, voice } = guide(view);
    root.replaceChildren(host, panel);
    UI.show('family');
    if (voice && !same) MediaAudio.Voice.line(voice, { interrupt: true });
    return panel;
  }
  function init(g, sync, settings, sound) {
    game = g;
    syncMode = sync;
    syncSettings = settings;
    soundSettings = sound;
    // 日付が変わったままホームや一覧を開いている場合も更新。
    const refresh = () => {
      if (!UI.onScreen('family') || !Players.current || Players.data.day?.date === Players.dateKey()) return;
      if (root.dataset.view === 'home') home();
      if (root.dataset.view === 'today') daily();
    };
    window.addEventListener('focus', refresh);
    setInterval(refresh, 30000);
  }
  function pick() {
    if (!Players.list.length) return create();
    const panel = screen('pick', 'だれが あそぶ？');
    const people = node('div','people');
    for (const user of Players.list) {
      const b = button('', '', () => choose(user), 'person');
      b.append(node('span','',user.icon), node('b','',user.name));
      people.append(b);
    }
    panel.append(people,button('addPlayer','＋ あたらしく つくる',create,'family-btn aqua'));
  }
  function create() {
    const panel = screen('create', 'なまえと マーク', Players.list.length ? pick : null);
    const form = node('form','new-player');
    const input = node('input','nickname');
    input.placeholder = 'ニックネーム';
    input.setAttribute('aria-label', 'ニックネーム');
    input.maxLength = 10;
    input.autocomplete = 'off';
    input.spellcheck = false;
    const icons = node('div','icons');
    let selected = Players.list.length % Players.icons.length;
    function mark(i) {
      selected = i;
      [...icons.children].forEach((b,n) => b.setAttribute('aria-pressed', String(n === i)));
    }
    Players.icons.forEach((icon,i) => icons.append(button('',icon,() => mark(i),'avatar')));
    mark(selected);
    const help = node('small','family-note','ほんみょうは いれないでね。このブラウザだけに のこるよ。');
    const submit = node('button','family-btn sun','これで あそぶ ▶');
    submit.id = 'makePlayer';
    form.append(input, icons, help, submit);
    form.onsubmit = e => {
      e.preventDefault();
      const name = input.value.trim();
      if (!name || Players.list.some(p => p.name === name)) {
        help.textContent = !name ? 'ニックネームを いれてね' : 'その なまえは もう あるよ。べつの なまえに してね。';
        input.focus();
        return;
      }
      choose(Players.register(name,Players.icons[selected]), true);
    };
    panel.append(form);
  }
  function choose(person, isNew) {
    Players.select(person);
    game.loadPlayer();
    syncSettings();
    home();
    if (!isNew) return;
    MediaAudio.Sfx.play('player_new');
    // 「よろしくね！」→ ホームの あいさつ の じゅん
    if (MediaAudio.Voice.line('player_new', { interrupt: true })) MediaAudio.Voice.line('g_home');
  }
  function normalMode() {
    game.daily = null;
    game.setPlayMode('normal');
    syncMode();
  }
  function home() {
    normalMode();
    const user = Players.current, day = Players.today();
    const panel = screen('home', user.icon + ' ' + user.name);
    panel.firstChild.append(button('switchPlayer','いれかえ',pick,'family-light'));
    const card = button('today','',daily,'today-card');
    const done = day.done === day.items.length;
    const stars = node('div','day-stars');
    day.items.forEach((_,i) => stars.append(node('span',i < day.done ? 'filled' : '', '★')));
    card.append(node('strong','',done ? 'きょうは ぜんぶ クリア！' : 'きょうの もんだい！'),
      stars,node('b','',day.done+' / '+day.items.length+' クリア　▶'));
    const row = node('div','family-row');
    row.append(button('freePlay','じゆうに あそぶ', () => game.toTitle(),'family-btn aqua'),
      button('records','きろくを みる',() => records()));
    panel.append(card,row,button('parents','⚙ おうちの ひとへ',settings,'family-light'));
  }

  function daily() {
    normalMode();
    const day = Players.today(), done = day.done === day.items.length;
    const panel = screen('today',done ? 'ぜんぶ クリア！' : 'きょうの もんだい',home);
    const list = node('ol','today-list');
    let focus;
    day.items.forEach((item,i) => {
      const s = subjects[item.id];
      const row = node('li', i < day.done ? 'finished' : i === day.done ? 'up-next' : '');
      row.append(node('b','',i < day.done ? '✓' : i+1),node('strong','',s.icon + ' ' + s.name),
        node('small','', (Learn.modes[item.id] ? 'コース' : 'レベル') + item.lv + '　ステージ' + (item.i+1)));
      list.append(row);
      if (i === day.done) focus = row;
    });
    panel.append(list);
    if (focus) list.scrollTop = focus.offsetTop - list.offsetTop;
    if (done) {
      panel.append(node('strong','stamp-note','💪 スタンプを もらったよ！'),button('seeStamp','スタンプを みる', () => records(),'family-btn sun'));
    } else {
      panel.append(button('startDaily',day.done ? 'つづきから ▶' : 'はじめる ▶',start,'family-btn sun'));
    }
  }
  function start() {
    const day = Players.data.day;
    if (day.date !== Players.dateKey() || day.done === day.items.length) return daily();
    const item = day.items[day.done];
    MediaAudio.Sfx.play('daily_start');
    game.daily = { date: day.date, index: day.done };
    game.setPlayMode(Players.mode(item));
    game.levelNo = Players.level(item);
    syncMode();
    game.enterStage(item.i);
  }
  function leave(destination = daily) {
    game.startDemo();
    Sound.suspend(false);
    MediaAudio.BGM.shuffle();
    if (destination === pick) normalMode();
    destination();
  }
  function clear() {
    const day = Players.data.day;
    const item = day.items[day.done];
    $('cMsg').textContent = item ? 'つぎは ' + subjects[item.id].name + '！' : 'ぜんぶ クリア！ スタンプ ゲット！';
    $('btnNext').textContent = item ? 'つぎへ ▶' : 'スタンプを みる';
    $('clearLevel').textContent = 'きょうの ' + day.done + ' / ' + day.items.length + '　' + $('clearLevel').textContent;
    // クリアの 声の あとに 案内（ぜんぶ おわったら スタンプの 音）
    if (item) MediaAudio.Voice.line('next_' + item.id);
    else {
      MediaAudio.Sfx.play('stamp_get');
      MediaAudio.Voice.line('stamp');
    }
  }
  function next() {
    const day = Players.data.day;
    if (day.done < day.items.length && day.date === Players.dateKey()) return start();
    game.startDemo();
    normalMode();
    MediaAudio.BGM.shuffle();
    if (day.done === day.items.length) records(new Date(day.date+'T12:00:00'));
    else daily();
  }

  function selectNumber(max, n, label) {
    const el = node('select','');
    el.setAttribute('aria-label',label);
    for (let i=1; i<=max; i++) el.add(new Option(String(i),String(i),false,n===i));
    return el;
  }
  function settings() {
    const panel = screen('settings','おうちの ひとへ',home);
    const config = Players.data.settings;
    const line = node('div','family-row');
    const count = selectNumber(10,config.count,'ステージ数');
    count.id = 'dayCount';
    line.append(node('label','',Players.current.name + ' の ステージ数'),count);
    const list = node('div','ranges');
    const fields = {};
    for (const [id,s] of Object.entries(subjects)) {
      const range = config.ranges[id];
      const row = node('div','range');
      row.dataset.subject = id;
      const label = node('label','');
      const check = node('input','');
      check.type = 'checkbox';
      check.checked = range.enabled;
      label.append(check,s.icon+' '+s.name);
      const lo = selectNumber(s.levels,range.min,s.name+' 下限');
      const hi = selectNumber(s.levels,range.max,s.name+' 上限');
      lo.onchange = () => { if (+lo.value > +hi.value) hi.value = lo.value; };
      hi.onchange = () => { if (+lo.value > +hi.value) lo.value = hi.value; };
      check.onchange = () => { lo.disabled = hi.disabled = !check.checked || s.levels===1; };
      check.onchange();
      row.append(label,node('small','',Learn.modes[id] ? 'コース' : 'レベル'),lo,'〜',hi);
      list.append(row);
      fields[id] = { check, lo, hi };
    }
    const note = node('small','family-note',Players.today().done ? '今日はすでにクリアした面があるので、変更は明日から反映します。' : '変更は今日から反映します。文章問題の1〜3は算数の6〜8です。');
    const row = node('div','family-row');
    row.append(button('soundSettings','おと・ヒント',soundSettings),
      button('saveDay','ほぞんする',() => {
        const ranges = {};
        for (const [id,f] of Object.entries(fields)) {
          ranges[id] = { enabled: f.check.checked, min: +f.lo.value, max: +f.hi.value };
        }
        if (!Object.values(ranges).some(r => r.enabled)) {
          note.textContent = 'ゲームを1つ以上選んでください。';
          return;
        }
        if (+count.value !== config.count || JSON.stringify(ranges) !== JSON.stringify(config.ranges)) {
          Players.configure({ count: +count.value, ranges });
        }
        home();
      },'family-btn sun'));
    panel.append(line,list,note,row);
  }

  function records(month = new Date()) {
    const data = Players.data;
    const panel = screen('records','きろくと スタンプ',home);
    const body = node('div','record-body');
    const calendar = node('div','calendar');
    const y = month.getFullYear(), m = month.getMonth();
    const bar = node('div','month');
    bar.append(button('prevMonth','◀',() => records(new Date(y,m-1,1)),'family-light'),
      node('strong','',y+'ねん '+(m+1)+'がつ'),button('nextMonth','▶',() => records(new Date(y,m+1,1)),'family-light'));
    calendar.append(bar);
    const grid = node('div','days');
    for (const d of ['にち','げつ','か','すい','もく','きん','ど']) grid.append(node('b','',d));
    for (let i=0;i<new Date(y,m,1).getDay();i++) grid.append(node('span',''));
    for (let i=1;i<=new Date(y,m+1,0).getDate();i++) {
      const key = Players.dateKey(new Date(y,m,i)), stamp = data.stamps.includes(key);
      const day = node('span',key === Players.dateKey() ? 'now' : '',i);
      if (stamp) {
        day.classList.add('stamped');
        day.append(node('b','','💪'));
        day.setAttribute('aria-label',i+'にち クリア');
      }
      grid.append(day);
    }
    calendar.append(grid);
    const scores = node('div','scores');
    const totals = Object.values(data.stats).reduce((t,r) => ({total:t.total+r.total,first:t.first+r.first}),{total:0,first:0});
    const rate = r => r.total ? Math.round(100*r.first/r.total)+'%' : '―';
    scores.append(node('strong','',Players.current.name + ' の きろく'));
    const metrics = [
      ['といた もんだい',totals.total+'もん'],['いっかいで せいかい', rate(totals)],
      ['ステージ クリア', data.clears+'かい'],['あつめた ほし', '★ '+Players.stars()],
      ['スタンプ',data.stamps.length+'にち'],['れんぞく',Players.streak()+'にち'],
    ];
    for (const [id,r] of Object.entries(data.stats)) metrics.push([subjects[id]?.name || 'おとな', r.first+'/'+r.total+'　'+rate(r)]);
    for (const [label,n] of metrics) {
      const line = node('div','score');
      line.append(label,node('b','',n));
      scores.append(line);
    }
    body.append(calendar,scores);
    panel.append(body);
  }
  return { init, pick, home, leave, clear, next };
})();
