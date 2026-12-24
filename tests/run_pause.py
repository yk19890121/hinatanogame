"""Check pause navigation with one completed daily stage in a disposable profile."""
from shutil import which
from sys import argv
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=which('chromium'))
    p = browser.new_page(viewport={'width': 796, 'height': 528})
    p.set_default_timeout(45000)
    errors = []
    p.on('pageerror', lambda e: errors.append(str(e)))
    p.goto(argv[1] if len(argv)>1 else 'http://127.0.0.1:8766/', wait_until='domcontentloaded')
    click, ev = p.click, p.evaluate
    p.fill('.nickname','ひなた')
    click('#makePlayer')
    ev("""()=>{
        Game.render=()=>{};
        Players.register('ふたりめ','🐼');
        Players.today().items=[{id:'normal',lv:1,i:0},{id:'seasons',lv:2,i:1}];
    }""")
    click('#today')
    click('#startDaily')
    ev("()=>{Game.reachGoal();for(let i=0;i<190;i++)Game.update(1/60)}")
    click('#btnNext')
    click('#btnPause')
    click('#btnPauseSettings')
    click('#btnSetBack')
    click('#btnResume')
    assert ev("Game.mode==='play'")
    click('#btnPause')
    assert ev('!banner.childElementCount')
    p.wait_for_timeout(500)
    for x,y in [(796,528),(568,320),(844,390),(1024,768)]:
        p.set_viewport_size(dict(width=x,height=y))
        assert ev("""()=>{const panel=document.querySelector('#scrPause .panel');
            return panel.scrollHeight<=panel.clientHeight && [...panel.querySelectorAll('button')].every(b=>{
                const r=b.getBoundingClientRect();
                return r.top>=0 && r.bottom<=innerHeight && r.left>=0 && r.right<=innerWidth && b.scrollWidth<=b.clientWidth;
            })}"""), x
        if x==796:
            p.screenshot(path='pause-check.png')
    click('#btnPausePlayer')
    click('.person:last-child')
    assert ev('Players.today().done===0 && !Game.daily')
    click('#switchPlayer')
    click('.person:first-child')
    click('#today')
    assert ev('Players.today().done===1')
    click('#startDaily')
    click('#btnPause')
    click('#btnPauseDaily')
    assert ev("scrFamily.dataset.view==='today' && Players.today().done===1")
    click('#startDaily')
    click('#btnPause')
    click('#btnToSelect')
    assert ev("UI.onScreen('select') && !Game.daily && Game.playMode==='seasons' && Game.levelNo===2")
    click('.stage-card[data-i="1"]')
    click('#btnPause')
    assert not p.is_visible('#btnPauseDaily')
    click('#btnToSelect')
    click('#btnSelBack')
    click('#btnLearnBack')
    click('#btnHome')
    assert ev('Players.today().done===1')
    click('#freePlay')
    p.locator('#btnPlay').dispatch_event('click')
    click('.stage-card[data-i="0"]')
    click('#btnPause')
    click('#btnPausePlayer')
    assert p.is_visible('.person:first-child')
    assert not errors, errors
    print('OK: pause navigation, daily progress, free play, 4 layouts')
    browser.close()
