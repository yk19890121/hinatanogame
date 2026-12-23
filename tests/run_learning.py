"""Run against a disposable browser profile and a local HTTP server."""
from pathlib import Path
from shutil import which
from playwright.sync_api import sync_playwright

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=which('chromium'))
    page = browser.new_page(viewport={'width': 844, 'height': 390})
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('response', lambda r: errors.append(r.url)
            if r.status >= 400 and r.url.startswith('http://127.0.0.1:8766/') else None)
    page.goto('http://127.0.0.1:8766/', wait_until='domcontentloaded')
    page.wait_for_function("typeof Game !== 'undefined' && Game.mode === 'demo'")
    page.evaluate("""() => {
        Game.render = () => {};
        for (const key of ['voice','music','sfx']) Game.setSetting(key, false);
    }""")
    page.add_script_tag(path=str(Path(__file__).with_name('learning.js')))
    counts = page.evaluate('testLearning()')
    assert counts == [120, 689, 840], counts
    assert not errors, errors
    print('OK:', *counts)
    browser.close()
