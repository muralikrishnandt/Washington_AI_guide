import time
from playwright.sync_api import sync_playwright


def next_page(page):
    with page.expect_navigation(timeout=30000, wait_until="domcontentloaded"):
        page.evaluate(
            """() => {
          try { allowConfirm = false; redirect2Home = false; } catch (e) {}
          onNext();
        }"""
        )
    time.sleep(0.5)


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
            time.sleep(0.3)
        next_page(page)  # About
        next_page(page)  # ZIP
        page.fill("#zipCode", "98101")
        page.evaluate(
            """() => { const dm=document.getElementById('dataModified'); if (dm) dm.value='Y'; }"""
        )
        next_page(page)
        print("PAGE", page.locator("h1").inner_text())
        # inspect MS checkbox handlers
        meta = page.evaluate(
            """() => {
          const ms = document.getElementById('MS');
          return {
            id: ms && ms.id,
            onclick: ms && ms.getAttribute('onclick'),
            onchange: ms && ms.getAttribute('onchange'),
            outer: ms && ms.outerHTML,
          };
        }"""
        )
        print("MS meta", meta)
        page.evaluate("() => { const ms=document.getElementById('MS'); if (ms) ms.click(); }")
        time.sleep(1.5)
        info = page.evaluate(
            """() => {
          const nodes = Array.from(document.querySelectorAll('div,section,dialog'));
          const interesting = nodes
            .filter(n => /attention|medicare|yes|continue/i.test(n.innerText || '') && (n.innerText||'').length < 1200)
            .slice(0, 10)
            .map(n => ({
              id: n.id,
              cls: n.className,
              display: getComputedStyle(n).display,
              visibility: getComputedStyle(n).visibility,
              text: (n.innerText || '').slice(0, 500),
            }));
          const visibleBtns = Array.from(document.querySelectorAll('button, input[type=button], a'))
            .filter(b => b.offsetParent !== null)
            .map(b => (b.innerText || b.value || '').trim())
            .filter(Boolean);
          return {
            checked: document.getElementById('MS')?.checked,
            interesting,
            visibleBtns: visibleBtns.slice(0, 40),
            dialogHtml: (document.querySelector('.ui-dialog') || {}).outerHTML,
          };
        }"""
        )
        print(info)
        # try clicking Yes if present
        page.evaluate(
            """() => {
          const btns = Array.from(document.querySelectorAll('button, input[type=button], a'));
          const yes = btns.find(b => /^\\s*yes\\s*$/i.test((b.innerText || b.value || '').trim()) && b.offsetParent !== null);
          if (yes) yes.click();
        }"""
        )
        time.sleep(0.5)
        page.evaluate(
            """() => { const dm=document.getElementById('dataModified'); if (dm) dm.value='Y'; try{allowConfirm=false;redirect2Home=false;}catch(e){}; onNext(); }"""
        )
        time.sleep(2)
        print("AFTER NEXT", page.locator("h1").inner_text() if page.locator("h1").count() else page.title())
        print("URL", page.url)
        browser.close()


if __name__ == "__main__":
    main()
