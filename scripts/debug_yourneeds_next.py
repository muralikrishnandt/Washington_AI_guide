import time
from playwright.sync_api import sync_playwright


def next_page(page):
    with page.expect_navigation(timeout=30000, wait_until="domcontentloaded"):
        page.evaluate(
            """() => { try{allowConfirm=false;redirect2Home=false;}catch(e){} onNext(); }"""
        )
    time.sleep(0.3)


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page()
        page.goto(
            "https://www.washingtonconnection.org/eapplication/home.go?action=Introduction&source=",
            wait_until="domcontentloaded",
        )
        if page.get_by_role("button", name="Close").count():
            page.get_by_role("button", name="Close").click()
        next_page(page)
        next_page(page)
        page.fill("#zipCode", "98101")
        page.evaluate("() => { const dm=document.getElementById('dataModified'); if(dm) dm.value='Y'; }")
        next_page(page)

        info = page.evaluate(
            """() => {
          const html = document.documentElement.innerHTML;
          // find onNext overrides / validate
          const snippets = [];
          for (const key of ['function onNext', 'function validate', 'selectedResources', 'showdialog', 'atLeastOne']) {
            let start = 0;
            for (let n=0; n<3; n++) {
              const i = html.indexOf(key, start);
              if (i < 0) break;
              snippets.push({key, text: html.slice(i, i+700)});
              start = i+1;
            }
          }
          return {
            onNext: (window.onNext||'').toString().slice(0,1500),
            formOnSubmit: document.forms[0] && document.forms[0].getAttribute('onsubmit'),
            snippets,
          };
        }"""
        )
        print("ONNEXT", info["onNext"])
        print("ONSUBMIT", info["formOnSubmit"])
        for s in info["snippets"]:
            print("\\n##", s["key"], "##\\n", s["text"][:500])

        # Check MS, close popup3, then inspect network via submit manually
        page.evaluate("() => document.getElementById('MS').click()")
        time.sleep(0.8)
        page.evaluate(
            """() => {
          const $ = window.jQuery;
          $(".ui-dialog:visible .ui-dialog-buttonset button").filter(function(){
            return /^\\s*yes\\s*$/i.test($(this).text());
          }).first().click();
        }"""
        )
        time.sleep(0.3)

        # Intercept what submit sends
        page.evaluate(
            """() => {
          const form = document.forms[0];
          const fd = new FormData(form);
          const entries = [];
          for (const [k,v] of fd.entries()) {
            if (k === 'selectedResources' || k === 'action' || k === 'dataModified' || k === 'next' || /zip|MS|resource/i.test(k)) {
              entries.push([k, String(v).slice(0,80)]);
            }
          }
          window.__entries = entries;
          // also list all checked
          window.__checked = Array.from(document.querySelectorAll('input[type=checkbox]:checked')).map(c => ({id:c.id,name:c.name,value:c.value}));
        }"""
        )
        print("ENTRIES", page.evaluate("() => window.__entries"))
        print("CHECKED", page.evaluate("() => window.__checked"))

        # Try clicking the actual Next input with Playwright locator (not onNext)
        try:
            with page.expect_navigation(timeout=20000, wait_until="domcontentloaded"):
                page.locator('input[name="next"]').click()
            print("CLICK NEXT OK", page.locator("h1").inner_text())
        except Exception as e:
            print("CLICK NEXT FAIL", e)
            # maybe modal still open?
            print(page.evaluate("""() => ({
              visibleDialogs: (window.jQuery ? window.jQuery('.ui-dialog:visible').length : -1),
              overlay: !!document.querySelector('.ui-widget-overlay'),
              allowConfirm: typeof allowConfirm !== 'undefined' ? allowConfirm : null,
            })"""))
        browser.close()


if __name__ == "__main__":
    main()
