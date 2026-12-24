// 開発用。ローカルのテスト専用ブラウザで実行（星を保存する）。
// ゲート間を移動し、ゲーム内時計を進めて、回答からゴールまでを検証する。
async function testLearning() {
  const game = Game;
  const check = (v, what) => { if (!v) throw Error(game.playMode + ' ' + game.levelNo + '-' + (game.stageIdx+1) + ' ' + what); };
  const run = condition => {
    for (let k=0; k<3600 && !condition(); k++) game.update(1/60);
    check(condition(), 'timeout ' + condition);
  };
  const seen = new Set();
  let count = 0, slots = 0;
  for (const [id, mode] of Object.entries(Learn.modes)) {
    game.setPlayMode(id);
    for (let lv=1; lv<=mode.levels; lv++) {
      game.setLevel(lv);
      for (let i=0; i<4; i++) {
        await game.enterStage(i);
        check(game.mode === 'play', 'start');
        if (id === 'flags') { // はいった すぐ後: 見る / 見ないで すすむ。えらぶまで せかいは とまる
          check(game.lessonStep === 'preview', 'preview');
          const t = game.time;
          game.update(1);
          check(game.time === t, 'preview freeze');
          game.unlockAt = 0;
          if (i % 2) document.querySelector('.preview-skip').click();
          else {
            document.querySelector('.preview-see').click();
            const names = [...document.querySelectorAll('.preview-flags li b')].map(b => b.textContent);
            const answers = game.lessonStage.questions.map(q => q.choices.find(c => c.id === q.answerId).text);
            check(names.join() === answers.join() && names.length === 7, 'preview list');
            game.unlockAt = 0;
            document.querySelector('.preview-go').click();
          }
          check(game.lessonStep === null && document.getElementById('learnPanel').hidden, 'preview closed');
        }
        check(!game.solids.some(s => s instanceof AnswerBlock), 'blocks');
        const boss = game.level.gates[4].boss;
        let correct = 0;
        for (let j=0; j<7; j++) {
          const g = game.level.gates[Math.min(j,4)];
          if (j<=4) game.hero.x = g.triggerX + 10;
          run(() => game.lessonStep === 'question');
          const q = g.quiz;
          const buttons = [...document.querySelectorAll('.choice')];
          check(q.uid === game.lessonStage.questions[j].uid && buttons.length === q.choices.length, 'order');
          seen.add(q.uid);
          slots++;
          const labels = () => buttons.map(b => b.querySelector('span').textContent);
          if (id === 'heritage') check(labels().every(t => !t), 'early reveal');
          const ok = i === 0 || (i === 2 && j !== 5) || (i === 3 && j%2 === 0);
          const pick = q.choices.findIndex(c => (c.id === q.answerId) === ok);
          game.unlockAt = 0;
          if (j%2) window.dispatchEvent(new KeyboardEvent('keydown',{code:'Digit'+(pick+1)}));
          else buttons[pick].click();
          if (ok) correct++;
          game.pickLesson(g,0);
          check(game.lessonStep === 'feedback' && g.log.solved === ok && g.log.picks.length === 1, 'answer');
          if (id === 'heritage') check(labels().every((t,k) => t === q.choices[k].text), 'country');
          if (id === 'pieces') { // こたえた あとも せんたくしが のこる
            const tags = [...document.querySelectorAll('.choice-tag')].map(e => e.textContent);
            check(document.querySelectorAll('.choice img').length === 4 && tags.length === (ok ? 1 : 2), 'keep choices');
          }
          const t = game.time;
          game.update(1);
          check(game.time === t, 'freeze');
          game.unlockAt = 0;
          document.querySelector('.lesson-next').click();
          game.advanceLesson(g);
          check(ok ? game.cutin && game.hero.forced === 'flex' : !game.cutin, 'cutin');
          run(() => !game.answering);
          if (j<4) check(g.state === 'open', 'wall');
          else check(boss.hp === 6-j, 'hp');
        }
        game.hero.x = game.level.goal.x + 150;
        run(() => game.mode === 'clear');
        check(game.qlog.length === 7 && document.querySelectorAll('#clearLog li').length === 7, 'log');
        check(game.stats.total === 7 && game.stats.correct === correct && game.stats.first === correct, 'score');
        check(game.starsFor(lv,i) === [3,1,3,2][i], 'stars');
        count++;
      }
    }
    console.log(id, count, seen.size, slots);
  }
  return [count, seen.size, slots];
}
