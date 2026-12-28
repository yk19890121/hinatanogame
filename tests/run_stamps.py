"""Disposable browser only. Check award thresholds, calendar, album and scoped reset."""
from shutil import which
from sys import argv
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=which('chromium'))
    p = browser.new_page(viewport={'width': 667, 'height': 375})
    errors = []
    p.on('pageerror', lambda e: errors.append(str(e)))
    ev, click = p.evaluate, p.click
    p.set_default_timeout(60000)
    p.clock.set_fixed_time('2026-03-12T06:00:00Z')
    p.goto(argv[1] if len(argv)>1 else 'http://127.0.0.1:8790/',wait_until='domcontentloaded')
    p.wait_for_function("typeof Game!=='undefined' && Game.mode==='demo'")
    ev("""()=>{
        Game.render=()=>{};
        Store.set('progress2',{stars:{'6-1':2}});
        Store.set('progressAdult',{stars:{'5-4':3}});
    }""")
    p.fill('.nickname','テスト')
    click('#makePlayer')
    ev("""()=>{
        Players.data.stamps.push('2026-03-11');
        Players.today().items=[{id:'normal',lv:1,i:0}];
        Players.data.settings.count=1;
        Game.setSetting('voice',false);
    }""")
    click('#album')
    assert '2 / 192' in p.inner_text('.seal-total')
    for subject in ev('Object.keys(Players.albums)'):
        p.select_option('.album-bar select',subject)
        click('.highlight .seal-slot:last-child button')
        p.wait_for_function("Game.mode==='play'||UI.onScreen('read')")
        assert ev('[Game.playMode,Game.levelNo,Game.stageIdx,Game.daily]')==[
            'normal' if subject=='word' else subject,6 if subject=='word' else 1,3,None]
        if subject=='kokugo':
            click('#btnReadBack')
        else:
            if subject=='flags':
                ev('Game.unlockAt=0')
                click('#learnPanel .preview-skip')
            click('#btnPause')
            assert p.inner_text('#btnPauseDaily')=='シールちょうへ'
            click('#btnPauseDaily')
        assert p.is_visible('.seal-book') and ev('!Game.albumRun && Players.today().done===0')
        print('album launch and back:',subject)
    p.select_option('.album-bar select','word')
    assert ev("document.querySelector('.highlight .seal').dataset.seal==='dragon5'")
    click('#familyBack')
    click('#today')
    click('#startDaily')

    def finish(first):
        ev("""n=>{
            for(let i=0;i<7;i++) Players.answer(Game,i<n);
            Object.assign(Game.stats,{first:n,total:7,correct:7});
            Game.reachGoal();
            for(let i=0;i<190;i++)Game.update(1/60);
        }""",first)
        assert ev("UI.onScreen('clear')")

    finish(3)
    assert not p.locator('#cMsg .seal').count()
    click('#btnNext')
    assert 'シール 0まい' in p.inner_text('.day-detail')
    click('.days button[aria-label^="11にち"]')
    assert 'しるしだけ' in p.inner_text('.day-detail')
    click('#goToday')
    click('#familyBack')
    click('#album')
    click('.seal-play:has(.tried)')
    assert ev('Game.mode==="play" && !Game.daily && Game.albumRun && Game.levelNo===1 && Game.stageIdx===0')
    finish(4)
    assert p.locator('#cMsg .new-seal').count()==1
    click('#btnAgain')
    finish(6)
    assert not p.locator('#cMsg .new-seal').count()
    assert ev('Game.starsFor(1,0)')==3
    click('#btnNext')
    assert p.is_visible('.highlight [data-seal="dragon0"]')
    assert ev('!Game.albumRun && Players.today().done===1')
    click('#familyBack')
    click('#records')
    assert 'シール 1まい' in p.inner_text('.day-detail')
    assert '13 / 21' in p.inner_text('.day-detail')
    click('.result-line button')
    click('.seal-slot button:has([data-seal=dragon0])')
    assert p.is_visible('dialog .seal')
    click('dialog button')
    click('#familyBack')
    click('#switchPlayer')
    click('#addPlayer')
    p.fill('.nickname','ふたりめ')
    click('#makePlayer')
    ev("""()=>{
        for(const {id,lv} of Players.collection()){
            Game.setPlayMode(Players.mode({id}));
            const rec=Game.record();
            for(let i=0;i<4;i++)rec.stars[Game.starKey(Players.level({id,lv}),i)]=2;
            Players.set(Game.recordKey(),rec);
        }
        Players.answer(Game,true);
        Family.home();
    }""")
    click('#album')
    assert '192 / 192' in p.inner_text('.seal-total')
    assert ev("""()=>{
        const seals=[...document.querySelectorAll('.seal-book .seal')];
        return new Set(seals.map(s=>s.dataset.seal)).size;
    }""")==192
    assert ev("""async()=>Promise.all([...document.querySelectorAll('.seal-book > .seal-row:nth-child(2) .seal-art')].map(async a=>{
        const img=new Image();img.src=a.style.backgroundImage.split('"')[1];await img.decode();return img.naturalWidth;
    }))""")==[1448]*4
    for width,height,minimum in [(933,693,40),(667,375,24),(568,320,8),(1024,768,40)]:
        p.set_viewport_size(dict(width=width,height=height))
        assert ev("""()=>{
          const book=document.querySelector('.seal-book');
          const bottom=book.getBoundingClientRect().bottom;
          const top=book.firstChild.getBoundingClientRect().bottom;
          return [...book.querySelectorAll('.seal')].filter(el=>{
            const r=el.getBoundingClientRect();
            return r.top>=top && r.bottom<=bottom;
          }).length;
        }""")>=minimum, width
    p.select_option('.album-bar select','adult')
    click('.highlight .seal-button')
    assert 'おとな' in p.inner_text('dialog')
    click('dialog button')
    click('#familyBack')
    click('#switchPlayer')
    click('.person:first-child')
    click('#parents')
    click('#resetHistory')
    click('#cancelReset')
    assert ev('Players.stars()')==8
    click('#resetHistory')
    click('#confirmReset')
    assert ev('[Players.stars(),Players.data.clears,Game.starsFor(1,0),Players.today().items.length,Game.settings.voice]')==[0,0,0,1,False]
    p.reload(wait_until='domcontentloaded')
    click('.person:first-child')
    assert ev('[Players.stars(),Players.data.stamps,Players.history(Players.dateKey())]')==[0,[],{}]
    click('#switchPlayer')
    click('.person:nth-child(2)')
    assert ev('Players.stars()')==384
    assert ev('Players.history(Players.dateKey())[Players.dateKey()].total')==1
    assert not errors,errors
    print('OK: 192 seals, 4 sheets, legacy, 1/2/3 stars, daily/free, calendar, reset, reload, profile isolation')
    browser.close()
