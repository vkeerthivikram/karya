"""Paired direct List and in-app navigation probes, using disposable SQLite.

python -m tools.benchmark_list_ui ../baseline-dist > list.jsonl
Each pair alternates build order. Fresh browser context per version and pair.
"""

import json
import os
import sys

from playwright.sync_api import sync_playwright
from tools.ui_character_smoke import fixture


OBSERVE = """start => {
  window.rows = null;
  const observer = new MutationObserver(() => {
    if (!document.querySelector('.taskRow') || !document.querySelector('#search:enabled')) return;
    window.rows = performance.now() - start;
    observer.disconnect();
  });
  observer.observe(document, {childList: true, subtree: true});
}"""


def trial(browser, base):
    page = browser.new_page(viewport={"width": 1280, "height": 820}, reduced_motion="reduce")
    page.set_default_timeout(12000)
    page.add_init_script(f"({OBSERVE})(0)")
    root = base + "/projects/1/"
    results = {}
    for mode in ["cold", "warm", "tab"]:
        if mode == "tab":
            page.goto(root + "board")
            page.locator(".card").first.wait_for()
            page.evaluate(f"""() => {{
              ({OBSERVE})(performance.now());
              document.querySelector('nav a[href="/projects/1/list"]').click();
            }}""")
        else:
            page.goto(root + "list", wait_until="commit")
        page.wait_for_function("window.rows")
        results[mode] = page.evaluate("window.rows")
        if mode == "cold":
            page.wait_for_load_state()
            page.wait_for_timeout(300)
            results["vista"] = page.evaluate("""performance.getEntriesByType('resource')
                .find(r=>r.name.endsWith('/vista.webp'))?.encodedBodySize || 0""")
        # Exercise an off-page match. Includes the server's catalog read.
        page.evaluate("""() => {
          window.resultTime = null;
          const observer = new MutationObserver(() => {
            if (document.querySelector('.taskRow[data-task-id="2999"]')) {
              window.resultTime = performance.now() - window.startSearch;
              observer.disconnect();
            }
          });
          observer.observe(document.body,{childList:true,subtree:true});
          window.startSearch = performance.now();
          const field = document.querySelector('#search');
          Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(field,'Work 2999');
          field.dispatchEvent(new Event('input',{bubbles:true}));
        }""")
        page.locator('.taskRow[data-task-id="2999"]').wait_for()
        results[mode + "Search"] = page.evaluate("window.resultTime")
    page.close()
    return results


if __name__ == "__main__":
    with fixture(sys.argv[1], 3000) as a, fixture("dist", 3000) as b, sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.getenv("KARYA_CHROMIUM"))
        versions = [("before", a), ("after", b)]
        for _ in range(10):
            for key, base in versions:
                print(json.dumps([key, trial(browser, base)]), flush=True)
            versions.reverse()
        browser.close()
