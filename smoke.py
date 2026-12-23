"""Offline Chromium acceptance suite."""

import os, sys, csv
from pathlib import Path
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("CHROME_BIN") or None)
    page = browser.new_page(viewport={"width": 1440, "height": 1100})
    page.set_default_timeout(4000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(Path("docs/index.html").resolve().as_uri())
    view = page.locator("#view")
    assert "630 other" in view.inner_text(), errors
    if "--capture" in sys.argv:
        page.screenshot(path="overview.png")
    page.select_option("#batch", "B004")
    assert "1,261" in view.inner_text() and "40 directory gaps" in view.inner_text()
    with page.expect_download() as info:
        view.locator("a").first.click()
    with info.value.path().open() as f:
        rows = list(csv.DictReader(f))
        assert len(rows) == 1 and rows[0]["run"] == "4"
    page.click("#reset")
    for width in [1440, 390]:
        page.set_viewport_size({"width": width, "height": 880})
        for i in range(10):
            page.locator("nav button").nth(i).click()
            assert view.locator("article").count()
            assert page.evaluate("document.body.scrollWidth<=innerWidth"), (i, width)
            if i == 5:
                page.select_option("#status", "Closed")
                assert "1 tickets" in view.inner_text()
            if i == 6:
                page.select_option("#plan", "PPO")
                assert "HMO" not in view.locator("tbody").inner_text()
            if i == 7:
                page.fill("#search", "X0040000")
                assert "B091" in view.inner_text()
    links = view.locator('a[href]:not([href^="data:"])')
    assert links.count() == 14
    for link in links.all():
        with page.expect_download() as info:
            link.click()
        result = info.value
        assert (
            result.path().read_bytes()
            == (Path("docs") / result.suggested_filename).read_bytes()
        )
    assert not errors, errors
    browser.close()
