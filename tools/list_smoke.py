"""Production List entry and catalog failure recovery on disposable data.

After npm run build, run python -m tools.list_smoke with KARYA_CHROMIUM.
"""

import os

from playwright.sync_api import expect, sync_playwright

from tools.ui_character_smoke import fixture


def exercise(browser, base):
    page = browser.new_page()
    errors, reads = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))

    def record(request):
        if request.url.endswith("/api/state"):
            h = request.headers
            reads.append((h["x-karya-view"], h.get("x-karya-filter"), h.get("x-karya-boot")))

    page.on("request", record)
    url = base + "/projects/1/list"
    page.goto(url)
    expect(page.locator(".ledgerTools")).to_contain_text("1–50 of 102")
    assert reads == [("list:1:1", None, "1")], reads
    page.get_by_role("button", name="Next", exact=True).click()
    expect(page.locator(".ledgerTools")).to_contain_text("51–100 of 102")
    assert reads[-1] == ("list:1:2", None, None)
    field = page.locator("#search")
    field.fill("Work 102")
    expect(page.locator(".taskRow")).to_have_count(1)
    expect(page.locator(".taskRow")).to_have_attribute("data-task-id", "102")
    assert reads[2:] == [("catalog:1", "q=work+102", None)], reads
    assert "page=" not in page.url
    page.goto(url + "?page=999")
    expect(page.locator(".ledgerTools")).to_contain_text("101–102 of 102")
    assert reads[3:] == [("list:1:999", None, "1")], reads
    page.goto(url + "?q=Work+77")
    expect(page.locator(".taskRow")).to_have_attribute("data-task-id", "77")
    assert reads[4:] == [("catalog:1", "q=work+77", "1")], reads

    # An early network rejection must not silently retry or become an
    # unhandled rejection if the entry module is still downloading.
    page.route("**/api/state", lambda route: route.abort(), times=1)
    page.goto(url)
    expect(page.get_by_text("Could not load Karya.", exact=False)).to_be_visible()
    assert len(reads) == 6, reads
    page.reload()
    expect(page.locator(".ledgerTools")).to_contain_text("1–50 of 102")
    assert len(reads) == 7, reads
    page.route("**/api/state", lambda route: route.fulfill(status=503, json={}), times=1)
    field.fill("K-101")
    retry = page.get_by_role("button", name="Refresh workspace", exact=True)
    expect(retry).to_be_visible()
    expect(page.locator(".taskRow")).to_have_count(0)
    assert len(reads) == 8, reads
    retry.click()
    expect(page.locator(".taskRow")).to_have_attribute("data-task-id", "101")
    assert reads[7:] == [("catalog:1", "q=%23101", None)] * 2, reads
    assert not errors, errors
    page.close()
    print("List startup, page navigation, clamping, off-page title and ID, failure and explicit retry passed")


if __name__ == "__main__":
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.getenv("KARYA_CHROMIUM"))
        with fixture(extra=100) as base:
            exercise(browser, base)
        with fixture(viewer=1) as base:
            denied = browser.new_page(extra_http_headers={"X-Fixture-User": "2"})
            denied.goto(base + "/projects/2/list")
            expect(denied.get_by_role("heading", name="Page unavailable")).to_be_visible()
            expect(denied.locator(".taskRow, #search")).to_have_count(0)
            print("Nonmember project List unavailable")
        browser.close()
