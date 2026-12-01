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

        popup3 = page.evaluate(
            """() => {
          const el = document.getElementById('hbeservicespopup3');
          return el ? {html: el.outerHTML.slice(0,2000), text: el.innerText.slice(0,1500)} : null;
        }"""
        )
        print("POPUP3 TEXT:\\n", popup3)

        # Also inspect dialog init for popup3 buttons
        init = page.evaluate(
            """() => {
          // search script tags inline for hbeservicespopup3
          const html = document.documentElement.innerHTML;
          const idx = html.indexOf('hbeservicespopup3');
          const snippets = [];
          let start = 0;
          while (snippets.length < 5) {
            const i = html.indexOf('hbeservicespopup3', start);
            if (i < 0) break;
            snippets.push(html.slice(Math.max(0,i-200), i+800));
            start = i + 1;
          }
          return snippets;
        }"""
        )
        for i, s in enumerate(init):
            print(f"\\n--- SNIPPET {i} ---\\n", s)

        page.evaluate("() => document.getElementById('MS').click()")
        time.sleep(1.2)
        state = page.evaluate(
            """() => {
          const $ = window.jQuery;
          const visible = $('.ui-dialog:visible').map(function(){
            return {
              title: $(this).find('.ui-dialog-title').text(),
              text: $(this).text().slice(0,600),
              buttons: $(this).find('button').map(function(){return $(this).text().trim();}).get(),
            };
          }).get();
          return {
            checked: $('#MS').is(':checked'),
            visible,
            popup3Open: $('#hbeservicespopup3').dialog('isOpen'),
            popup2Open: $('#hbeservicespopup2').dialog('isOpen'),
          };
        }"""
        )
        print("STATE", state)

        # Click Yes on visible dialog via jQuery
        page.evaluate(
            """() => {
          const $ = window.jQuery;
          const btn = $(".ui-dialog:visible .ui-dialog-buttonset button").filter(function(){
            return /^\\s*yes\\s*$/i.test($(this).text());
          }).first();
          if (btn.length) btn.trigger('click');
        }"""
        )
        time.sleep(0.5)
        after = page.evaluate(
            """() => {
          const $ = window.jQuery;
          return {
            checked: $('#MS').is(':checked'),
            selected: $(":input[type='checkbox']:checked").map(function(){return this.id;}).get(),
            popup3Open: $('#hbeservicespopup3').dialog('isOpen'),
            popup2Open: $('#hbeservicespopup2').dialog('isOpen'),
            formAction: document.forms[0] && document.forms[0].action,
          };
        }"""
        )
        print("AFTER YES", after)

        # manually set selectedResources and submit like Next
        nav = page.evaluate(
            """() => {
          const $ = window.jQuery;
          // ensure MS checked
          $('#MS').prop('checked', true);
          $('#dataModified').val('Y');
          // dump serialized selected
          const ser = $("input[name=selectedResources]:checked").serialize();
          try{allowConfirm=false;redirect2Home=false;}catch(e){}
          return {ser, ms:$('#MS').is(':checked')};
            }"""
        )
        print("SER", nav)
        try:
            with page.expect_navigation(timeout=20000, wait_until="domcontentloaded"):
                page.evaluate(
                    """() => { try{allowConfirm=false;redirect2Home=false;}catch(e){} onNext(); }"""
                )
            print("OK", page.locator("h1").inner_text())
        except Exception as e:
            print("FAIL", e)
            print(page.evaluate("() => document.body.innerText.slice(0,1500)"))
        time.sleep(2)
        browser.close()


if __name__ == "__main__":
    main()
