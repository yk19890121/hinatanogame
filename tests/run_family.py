"""Run in a disposable Chromium profile. Optional argument: URL of game."""
from sys import argv
from shutil import which
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=which('chromium'))
    p = browser.new_page(viewport={'width': 844, 'height': 390})
    errors = []
    p.on('pageerror', lambda e: errors.append(str(e)))
    p.set_default_timeout(60000)
    click, ev = p.click, p.evaluate
    p.clock.set_fixed_time('2026-03-12T06:00:00Z')
    p.goto(argv[1] if len(argv)>1 else 'http://127.0.0.1:8766/', wait_until='domcontentloaded')

    def wait_stage():
        p.wait_for_function("Game.mode==='play'||UI.onScreen('read')")
        if ev("Game.lessonStep==='preview'"):  # こっき: こたえを 見る / 見ないで すすむ
            ev('Game.unlockAt=0')
            click('#learnPanel .preview-skip')

    def ready():
        p.wait_for_function("typeof Game !== 'undefined' && Game.mode === 'demo'")
        ev("Game.render=()=>{}")

    ready()
    ev("Store.set('progress2',{stars:{'1-1':3}})")
    p.fill('.nickname','テスト')
    click('#makePlayer')
    assert ev('Players.stars()') == 3
    assert len(set(ev("Players.today().items.map(x=>x.id)"))) == 3
    ev("['voice','music','sfx'].forEach(k=>Game.setSetting(k,false))")
    click('#parents')
    click('#soundSettings')
    click('#btnSetBack')
    ev("document.querySelectorAll('.range input:checked').forEach(b=>b.click())")
    click('#saveDay')
    assert p.is_visible('#saveDay')
    ev("document.querySelectorAll('.range input').forEach(b=>b.click())")
    p.select_option('#dayCount','10')
    p.select_option('[data-subject=word] select:first-of-type','3')
    click('#saveDay')
    items = ev("Players.today().items")
    assert len(set(x['id'] for x in items)) == 10
    click('#today')
    click('#startDaily')

    for i,item in enumerate(items):
        print(i,item,flush=True)
        wait_stage()
        if item['id']=='kokugo':
            ev("()=>{for(let n=0;n<30 && btnReadStart.hidden;n++)btnReadNext.click();btnReadStart.click()}")
        assert ev('Game.mode')=='play'
        assert ev('Game.stageIdx')==item['i']
        assert ev('Game.levelNo')==(8 if item['id']=='word' else item['lv'])
        if i==0:
            click('#btnPause')
            click('#btnPauseDaily')
            assert ev('Players.today().done')==0
            click('#startDaily')
            wait_stage()
            if item['id']=='kokugo':
                ev("()=>{for(let n=0;n<30 && btnReadStart.hidden;n++)btnReadNext.click();btnReadStart.click()}")
        ev("""()=>{
            const G=Game;
            const run=f=>{for(let k=0;k<3600&&!f();k++)G.update(1/60);if(!f())throw Error(f)};
            for(let j=0;j<7;j++){
                const g=G.level.gates[Math.min(j,4)];
                if(j<=4)G.hero.x=g.triggerX+10;
                if(G.lesson){
                    run(()=>G.lessonStep==='question');
                    G.unlockAt=0;
                    G.pickLesson(g,g.quiz.choices.findIndex(c=>c.id===g.quiz.answerId));
                    G.unlockAt=0;
                    G.advanceLesson(g);
                }else{
                    run(()=>G.qlog.length===j+1 && UI.quizOpen() && G.time-G.quizAt>.36 && !G.dodging());
                    if(G.kokugo) G.answerChoice(g.quiz.answer);
                    else {
                        G.hero.canAnswer=true;
                        G.hitBlock(g.blocks.find(b=>b.value===g.quiz.answer));
                    }
                }
                if(!g.log.solved)throw Error('question '+j);
                run(()=>!G.answering);
            }
            G.hero.x=G.level.goal.x+150;
            run(()=>G.mode==='clear');
        }""")
        assert ev('Players.today().done')==i+1
        assert ev('Players.data.stats')[item['id']]==dict(first=7,total=7)
        if i==0:
            p.reload(wait_until='domcontentloaded')
            ready()
            click('.person')
            assert ev('Players.today().items')==items
            click('#today')
            click('#startDaily')
        else:
            click('#btnNext')
    assert p.is_visible('.days .stamped')
    click('#prevMonth')
    click('#nextMonth')
    click('#familyBack')
    click('#parents')
    p.select_option('#dayCount','1')
    click('#saveDay')
    assert ev('Players.today().done')==10
    click('#switchPlayer')
    click('#addPlayer')
    p.fill('.nickname','テスト')
    click('#makePlayer')
    assert p.is_visible('.nickname')
    p.fill('.nickname','ふたりめ')
    click('#makePlayer')
    assert ev('[Players.stars(),Players.data.clears,Players.today().items.length,Game.settings.voice]')==[0,0,3,True]
    click('#freePlay')
    click('#btnHome')
    click('#switchPlayer')
    click('.person:first-child')
    assert ev('Players.data.clears')==10
    p.clock.set_fixed_time('2026-03-13T06:00:00Z')
    ev("window.dispatchEvent(new Event('focus'))")
    assert ev('[Players.data.day.items.length,Players.data.day.done,Players.streak()]')==[1,0,1]
    assert not errors,errors
    print('OK: 10 subjects, 70 answers, profiles, reload, daily settings and stamps')
    browser.close()
