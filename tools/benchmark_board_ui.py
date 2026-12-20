"""Compare two production clients against identical, disposable SQLite fixtures.

Run python -m tools.benchmark_board_ui ../baseline-dist --pairs 8 from the
candidate checkout after npm run build. KARYA_CHROMIUM can select a binary.
Each JSON line is one fresh browser context. Timings are milliseconds to
DOM mutation for visits and the first (possibly optimistic) lane change.
Confirmed measures change event to responseEnd of the successful PATCH.
The local arrays contain six cycles of extend, narrow to one, restore all.
"""

import argparse
import json
import os

from playwright.sync_api import sync_playwright
from tools.ui_character_smoke import fixture


SEARCH = """async () => {
    const input = document.querySelector('#search'), times = [];
    const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
    for (let i = 0; i < 6; i++) {
        for (const term of ['work', 'work 2999', 'wor']) {
            await new Promise(resolve => requestAnimationFrame(resolve));
            const start = performance.now();
            set.call(input, term);
            await new Promise((resolve, reject) => {
                const timeout = setTimeout(() => reject(Error('Search timed out: ' + term)), 10000);
                const observer = new MutationObserver(() => {
                    if (input.getAttribute('value') !== term) return;
                    const cards = document.querySelectorAll('[data-task-id]');
                    if (term === 'work 2999'
                        ? cards.length !== 1 || cards[0].dataset.taskId !== '2999'
                        : cards.length <= 1) return;
                    times.push(performance.now() - start);
                    observer.disconnect();
                    clearTimeout(timeout);
                    resolve();
                });
                observer.observe(document.body, {
                    childList: true, subtree: true, attributes: true, attributeFilter: ['value']
                });
                input.dispatchEvent(new Event('input', {bubbles: true}));
            });
        }
    }
    return times;
}"""


def trial(browser, base):
    page = browser.new_page(viewport={"width": 1440, "height": 950}, reduced_motion="reduce")
    page.set_default_timeout(20000)
    page.add_init_script("""new MutationObserver((_, observer) => {
        if (document.querySelector('[data-task-id]')) {
            window.first = performance.now();
            observer.disconnect();
        }
    }).observe(document, {subtree: true, childList: true})""")
    results = {}
    for view in ("board", "list", "board?q=wor", "list?q=wor"):
        page.goto(base + "/projects/1/" + view, wait_until="commit")
        page.wait_for_function("window.first")
        results[view] = page.evaluate("window.first")
        if view == "board":
            page.wait_for_load_state()
            results["vistaBytes"] = page.evaluate("""performance.getEntriesByType('resource')
                .find(r => r.name.endsWith('/vista.webp'))?.encodedBodySize || 0""")
            card = page.locator('[data-task-id="2"]')
            card.click()
            status = page.locator(".properties select").first
            status.wait_for()
            page.evaluate("""document.addEventListener('change', () => {
                const start = window.writeStart = performance.now();
                new MutationObserver((_, observer) => {
                    if (document.querySelector('[data-status="Done"] [data-task-id="2"]')) {
                        window.moved = performance.now() - start;
                        observer.disconnect();
                    }
                }).observe(document.body, {subtree: true, childList: true});
            }, {once: true, capture: true})""")
            with page.expect_response(lambda r: r.url.endswith("/api/tasks/2") and r.request.method == "PATCH") as saved:
                status.select_option("Done")
            assert saved.value.ok
            saved.value.body()
            page.wait_for_url(base + "/projects/1/board")
            page.locator(".taskPanel").wait_for(state="hidden")
            results["confirmed"] = page.evaluate("""performance.getEntriesByType('resource')
                .filter(r=>r.name.endsWith('/api/tasks/2') && r.startTime>=window.writeStart)
                .at(-1).responseEnd-window.writeStart""")
            page.wait_for_function("window.moved")
            results["optimistic"] = page.evaluate("window.moved")
            card.click()
            # The lane can move before the write and drawer navigation finish.
            with page.expect_response(lambda r: r.url.endswith("/api/tasks/2") and r.request.method == "PATCH") as reset:
                status.select_option("To do")
            assert reset.value.ok
            page.wait_for_url(base + "/projects/1/board")
            page.locator(".taskPanel").wait_for(state="hidden")
            page.locator('[data-status="To do"] [data-task-id="2"]').wait_for()
        if "?" in view:
            results[view + " local"] = page.evaluate(SEARCH)
    page.close()
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline_dist")
    parser.add_argument("--pairs", type=int, default=8)
    args = parser.parse_args()
    with fixture(args.baseline_dist, 3000) as a, fixture("dist", 3000) as b, sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.getenv("KARYA_CHROMIUM"))
        versions = [("before", a), ("after", b)]
        for i in range(args.pairs):
            for key, base in versions:
                print(json.dumps([key, trial(browser, base)]), flush=True)
            versions.reverse()
        browser.close()
