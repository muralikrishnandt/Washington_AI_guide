import time
from playwright.sync_api import sync_playwright


def next_page(page):
    with page.expect_navigation(timeout=30000, wait_until="domcontentloaded"):
        page.evaluate(
            """() => { try{allowConfirm=false;redirect2Home=false;}catch(e){} onNext(); }"""
        )
    time.sleep(0.4)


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
        print("h1", page.locator("h1").inner_text())

        fn = page.evaluate(
            """() => {
          const src = (window.appleHealthAndLtcPopupMSPOnly || '').toString();
          // also search scripts
          const scripts = Array.from(document.scripts).map(s => s.src || '').filter(Boolean);
          return {fn: src.slice(0, 2500), scripts: scripts.slice(0, 30)};
        }"""
        )
        print("FN", fn["fn"][:2000])
        print("SCRIPTS", fn["scripts"])

        # click MS then use jQuery UI buttons properly
        page.evaluate("() => document.getElementById('MS').click()")
        time.sleep(1)
        result = page.evaluate(
            """() => {
          // find open dialog with Yes
          const $ = window.jQuery || window.$;
          if ($) {
            const open = $('.ui-dialog:visible');
            const info = open.map(function(){ return $(this).text().slice(0,200); }).get();
            // click Yes in buttonpane of attention dialog
            const btn = $(".ui-dialog:visible .ui-dialog-buttonset button").filter(function(){
              return /^\\s*yes\\s*$/i.test($(this).text());
            }).first();
            if (btn.length) {
              btn.click();
              return {method:'jquery', info, remaining: $('.ui-dialog:visible').length};
            }
          }
          return {method:'none', hasJQ: !!(window.jQuery||window.$)};
        }"""
        )
        print("CLICK", result)
        time.sleep(0.5)
        page.evaluate("() => { const dm=document.getElementById('dataModified'); if(dm) dm.value='Y'; }")
        try:
            with page.expect_navigation(timeout=15000, wait_until="domcontentloaded"):
                page.evaluate(
                    """() => { try{allowConfirm=false;redirect2Home=false;}catch(e){} onNext(); }"""
                )
            print("NAV OK", page.locator("h1").inner_text(), page.url[:80])
        except Exception as e:
            print("NAV FAIL", e)
            print("still", page.locator("h1").inner_text())
            # validation messages
            print(page.evaluate("""() => document.body.innerText.includes('select') """))
            errs = page.evaluate(
                """() => Array.from(document.querySelectorAll('.error,.errorText,font[color=red]')).map(e=>e.innerText.trim()).filter(Boolean)"""
            )
            print("errs", errs)
        browser.close()


if __name__ == "__main__":
    main()
