"""Browser checks only. Playwright is not a pipeline dependency."""
import os
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.getenv('CHROME_BIN') or None)
    page=browser.new_page(viewport={'width':1440,'height':1050})
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(Path('docs/index.html').resolve().as_uri())
    view=page.locator('#view')
    assert '25,507' in view.inner_text()
    if '--capture' in sys.argv:
        page.screenshot(path='overview.png')
    page.select_option('select','B04')
    assert '4,315' in view.inner_text()
    for width in [1440,390]:
        page.set_viewport_size({'width':width,'height':880})
        for i in range(7):
            page.locator('nav button').nth(i).click()
            assert view.locator('article').count()
            assert page.evaluate('document.body.scrollWidth<=innerWidth')
            if i==3:
                page.select_option('select','PPO')
                assert 'HMO' not in view.locator('tbody').inner_text()
            if i==4:
                page.select_option('select','L03999')
                assert '$8.25' in view.inner_text()
    assert view.locator('a').count()==6
    for link in view.locator('a').all():
        with page.expect_download() as info:
            link.click()
        result=info.value
        assert result.path().read_bytes()==(Path('docs')/result.suggested_filename).read_bytes()
    assert not errors,errors
    browser.close()
