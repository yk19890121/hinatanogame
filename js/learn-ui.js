'use strict';
const LearnUI = (() => {
  const panel = document.getElementById('learnPanel');
  const node = (tag, cls, text = '') => {
    const el = document.createElement(tag);
    el.className = cls;
    el.textContent = text;
    return el;
  };
  function menu(select) {
    for (const [id, mode] of Object.entries(Learn.modes)) {
      const button = node('button', 'course');
      button.dataset.id = id;
      const icon = node('span', '', mode.icon);
      icon.setAttribute('aria-hidden', 'true');
      button.append(icon, mode.name);
      button.onclick = () => {
        Sound.play('select');
        select(id);
      };
      document.getElementById('learnGrid').append(button);
    }
  }
  function loading(failed) {
    document.getElementById('loadText').textContent = failed ? 'よみこめなかったよ' : 'じゅんび ちゅう…';
    document.getElementById('loadRetry').hidden = !failed;
  }
  function hide() {
    panel.hidden = true;
    panel.replaceChildren();
    document.body.classList.remove('studying');
  }
  function show(game, gate, index) {
    const q = gate.quiz, stage = game.lessonStage;
    const card = node('div', 'lesson-card ' + q.mode);
    const head = node('div', 'lesson-head');
    const pause = node('button', 'lesson-pause', 'Ⅱ');
    pause.setAttribute('aria-label', 'ひとやすみ');
    pause.onclick = () => game.pause();
    const prompt = q.mode === 'seasons' ? 'よく みかけるのは どの きせつ？' : q.text;
    head.append(node('b', '', (index >= 4 ? 'ボス ' : '') + (index+1) + ' / 7'), node('strong', '', prompt), pause);
    const main = node('div', 'lesson-main');
    if (q.image) {
      const art = node('div', 'lesson-art');
      art.append(Learn.picture(stage, q));
      if (q.caption) art.append(node('strong', 'lesson-caption', q.caption));
      main.append(art);
    }
    const right = node('div', 'lesson-right');
    if (q.name) right.append(node('strong', 'place', q.name), node('div', 'clue', q.explanation));
    if (q.hint) {
      const hint = node('button', 'lesson-hint', 'ヒントを みる');
      hint.onclick = () => {
        if (game.lessonStep !== 'question' || game.mode !== 'play') return;
        gate.log.hintUsed = true;
        MediaAudio.Sfx.play('quiz_hint');
        hint.replaceWith(node('div', 'clue', q.hint));
      };
      right.append(hint);
    }
    const choices = node('div', 'lesson-choices');
    q.choices.forEach((c, i) => {
      const button = node('button', 'choice');
      button.append(node('b', 'choice-no', i+1));
      if (c.image) {
        const img = stage.images.get(c.image).cloneNode();
        img.alt = (q.name ? 'こっき ' : 'くみあわせ ') + (i+1);
        button.append(img);
      }
      button.append(node('span', 'choice-label', c.image ? '' : c.text));
      button.onclick = () => {
        if (gate.quiz === q) game.pickLesson(gate, i);
      };
      choices.append(button);
    });
    right.append(choices);
    main.append(right);
    const foot = node('div', 'lesson-foot');
    foot.setAttribute('aria-live', 'polite');
    foot.append(node('span', '', ({
      pieces: 'まわしても うらがえしても いいよ',
      blocks: 'うえの つみきの したに すきまは ないよ',
      heritage: 'こっきを ひとつ えらぼう',
    })[q.mode] || 'こたえを ひとつ えらぼう'));
    const next = node('button', 'lesson-next', 'つぎへ ▶');
    next.hidden = true;
    next.onclick = () => {
      if (gate.quiz === q) game.advanceLesson(gate);
    };
    foot.append(next);
    card.append(head, main, foot);
    panel.replaceChildren(card);
    panel.hidden = false;
    document.body.classList.add('studying');
  }

  /* こっき: ステージに 入った すぐ後。こたえ（正解の 国旗と 名前）を 見るか、見ないで すすむかを えらぶ。
     クイズと おなじ パネルに だすので、そのあいだ せかいは とまる */
  function preview(game) {
    const stage = game.lessonStage;
    const button = (cls, text, fn) => {
      const b = node('button', cls, text);
      b.onclick = () => {
        if (game.lessonStep !== 'preview' || game.mode !== 'play' || performance.now() < game.unlockAt) return;
        b.blur();
        game.unlockAt = performance.now() + 350; // れんだで つぎの ボタンまで おさない
        fn();
      };
      return b;
    };
    const card = (title, main, foot) => {
      const box = node('div', 'lesson-card preview');
      const head = node('div', 'lesson-head');
      const pause = node('button', 'lesson-pause', 'Ⅱ');
      pause.setAttribute('aria-label', 'ひとやすみ');
      pause.onclick = () => game.pause();
      head.append(node('b', '', stage.questions.length + 'もん'), node('strong', '', title), pause);
      box.append(head, main, foot);
      panel.replaceChildren(box);
    };
    const ask = () => {
      const main = node('div', 'preview-ask');
      main.append(node('p', '', 'こたえを さきに みる？'), button('preview-see', '👀 みる', list),
        button('preview-skip', 'みないで すすむ ▶', () => game.closePreview()));
      card('こっきの もんだい', main, node('div', 'lesson-foot', 'みると こっきの なまえを おぼえられるよ'));
    };
    const list = () => {
      Sound.play('select');
      const flags = node('ul', 'preview-flags');
      for (const q of stage.questions) {
        const item = node('li', '');
        const img = stage.images.get(q.image).cloneNode();
        img.alt = '';
        // 長い 名前は「・」や「れんぽう」の ところで おる
        const name = node('b', '');
        q.choices.find(c => c.id === q.answerId).text.split(/(?<=・)|(?=れんぽう|きょうわこく)/)
          .forEach((part, k) => { if (k) name.append(document.createElement('wbr')); name.append(part); });
        item.append(img, name);
        flags.append(item);
      }
      const foot = node('div', 'lesson-foot');
      foot.append(button('lesson-next preview-go', 'おぼえた！ はじめる ▶', () => game.closePreview()));
      card('この ステージの こっき', flags, foot);
    };
    ask();
    panel.hidden = false;
    document.body.classList.add('studying');
  }

  function detail(q) {
    const answer = q.choices.find(c => c.id === q.answerId);
    if (q.mode === 'blocks') return (q.layerCounts.length > 1 ? 'したから ' + q.layerCounts.join(' ＋ ') + ' ＝ ' : 'ぜんぶで ') + answer.text + 'こ';
    if (q.mode === 'pieces') return answer.id + 'ばんで つくれるよ';
    if (q.mode === 'space') return answer.text + '（' + q.classification + '）';
    if (q.mode === 'odd') return q.explanation;
    return answer.text + ' だよ';
  }
  function feedback(stage, q) {
    panel.querySelectorAll('.choice').forEach((button, i) => {
      const c = q.choices[i], ok = c.id === q.answerId;
      button.disabled = true;
      if (q.mode === 'heritage') {
        button.querySelector('img').alt = '';
        button.querySelector('span').textContent = c.text;
        if (ok && q.solved) {
          MediaAudio.Sfx.play('flag_break');
          shatter(button);
        }
      }
      if (ok || c.id === q.picks[0]) {
        button.classList.add(ok ? 'right' : 'wrong');
        button.querySelector('b').textContent = ok ? '○' : '×';
      }
    });
    const hint = panel.querySelector('.lesson-hint');
    if (hint) hint.hidden = true;
    if (q.mode === 'pieces') {
      // せんたくしは のこして、えらんだ ものと 正解に ふだを つける。左の 形は 分け方の 絵に かえる
      panel.querySelectorAll('.choice').forEach((button, i) => {
        const c = q.choices[i], ok = c.id === q.answerId, mine = c.id === q.picks[0];
        if (!ok && !mine) return button.classList.add('other');
        button.append(node('em', 'choice-tag', (ok ? (mine ? 'せいかい！' : 'こっちが せいかい') : 'えらんだ こたえ').replace(' ', matchMedia('(max-height:480px)').matches ? '\n' : ' ')));
      });
      const solution = stage.images.get(q.solution).cloneNode();
      solution.alt = 'くみあわせの れい';
      panel.querySelector('.lesson-art').replaceChildren(solution, node('strong', 'lesson-caption', 'こうやって つくれるよ'));
    } else if (q.solution) {
      const right = panel.querySelector('.lesson-right');
      const solution = stage.images.get(q.solution).cloneNode();
      solution.alt = 'だんごとの かず';
      right.replaceChildren(solution);
      const chosen = q.choices.find(c => c.id === q.picks[0]);
      const caption = node('div', q.solved ? 'yes' : 'no', 'えらんだ こたえ　' + chosen.text + 'こ');
      right.append(caption);
    }
    const message = panel.querySelector('.lesson-foot span');
    message.replaceChildren(node('b', q.solved ? 'yes' : 'no', q.solved ? '○ せいかい！ ' : '× おしい！ '), detail(q));
    panel.querySelector('.lesson-next').hidden = false;
  }

  function shatter(button) {
    if (matchMedia('(prefers-reduced-motion: reduce)').matches || !button.animate) return;
    const img = button.querySelector('img');
    for (let i = 0; i < 4; i++) {
      const piece = img.cloneNode();
      piece.className = 'shard';
      button.append(piece);
      const x = i % 2 ? 1 : -1, y = i < 2 ? -1 : 1;
      piece.style.clipPath = 'inset(' + (y > 0 ? '50%' : '0') + ' ' + (x < 0 ? '50%' : '0') + ' ' +
        (y < 0 ? '50%' : '0') + ' ' + (x > 0 ? '50%' : '0') + ')';
      const anim = piece.animate([{ transform: 'none' }, { transform: 'translate(' + x*40 + '%, ' + y*60 + '%) rotate(' + x*y*30 + 'deg)', opacity: 0 }], 480);
      anim.onfinish = () => piece.remove();
    }
  }

  function review(list, stage, log) {
    list.replaceChildren();
    log.forEach((q, i) => {
      const row = node('li', 'word lesson-log' + (q.miss ? ' miss' : ''));
      const label = id => q.choices.find(c => c.id === id).text || id + 'ばん';
      row.append(node('strong', q.solved ? 'yes' : 'no', (q.solved ? '○ ' : '× ') + (i+1) + '　' + (q.caption || q.name || q.text)));
      if (q.image) {
        const art = node('div', 'review-art');
        art.append(Learn.picture(stage, q));
        if (q.solution) art.append(stage.images.get(q.solution).cloneNode());
        row.append(art);
      }
      if (q.mode === 'heritage') {
        const flags = node('div', 'review-flags');
        for (const c of q.choices) {
          const flag = node('span', '');
          flag.append(stage.images.get(c.image).cloneNode(), c.text);
          flags.append(flag);
        }
        row.append(flags);
      }
      row.append(node('div', '', 'えらんだ こたえ　' + label(q.picks[0])),
        node('div', 'yes', 'せいかい　' + label(q.answerId)));
      if (q.mode === 'odd' || q.layerCounts || q.classification) row.append(node('div', '', detail(q)));
      list.append(row);
    });
    list.scrollTop = 0;
  }
  return { menu, loading, hide, show, preview, feedback, review };
})();
